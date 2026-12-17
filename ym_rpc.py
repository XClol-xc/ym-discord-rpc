import asyncio
import ctypes
import json
import os
import sys
import threading
import time
from urllib.parse import quote, urlencode
import urllib.request

import win32gui
import win32process
from pypresence import ActivityType, Presence
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
)

APP_ID = "1545461314778828921"
POLL_SECONDS = 2
DESKTOP_APP_ID = "ru.yandex.desktop.music"

MARKERS = ("яндекс музыка", "yandex music", "яндекс.музыка")
BROWSER_PROCESSES = ("chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "browser.exe", "browser_1.exe")
BROWSER_MARKS = ("chrome", "edge", "firefox", "opera", "yandex")

TIMER_ENABLED = True
YM_COVER_ENABLED = True
DEEZER_COVER_ENABLED = True
ITUNES_COVER_ENABLED = True
BUTTONS_ENABLED = True
YANDEX_BUTTON_LABEL = "Слушать"
ABOUT_BUTTON_LABEL = "Про Хс"
ABOUT_BUTTON_URL = "https://xc-web-os-updated-4-1.vercel.app"
BRAND_TEXT = "by: Xc"
BRAND_ASSET = "xc_badge"
BRAND_ASSET_UPLOADED = False
ARTIST_AVATAR_ENABLED = True
STATS_FILE = os.path.join(os.path.dirname(__file__), "ym_stats.json")
AUTH_HINT_FILE = os.path.join(os.path.dirname(__file__), "ym_auth.txt")
YM_AUTH_TIMEOUT = 300
YM_TOKEN_FILE = os.path.join(os.path.dirname(__file__), "ym_token.enc")
LOG_FILE = os.path.join(os.path.dirname(__file__), "ym_rpc.log")
LOG_MAX_BYTES = 256 * 1024

COVER_CACHE = {}


def log(message):
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
    try:
        if os.path.isfile(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
            os.replace(LOG_FILE, LOG_FILE + ".1")
    except Exception:
        pass
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    if sys.stdout is not None:
        try:
            print(line)
        except Exception:
            pass

PLAYING = PlaybackStatus.PLAYING

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def process_name(hwnd):
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def enum_windows():
    results = []

    def callback(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            text = win32gui.GetWindowText(hwnd)
            if text.strip():
                results.append((hwnd, text))
        return True

    win32gui.EnumWindows(callback, None)
    return results


def yandex_tab_active():
    for hwnd, title in enum_windows():
        low = title.lower()
        if any(m in low for m in MARKERS) and process_name(hwnd) in BROWSER_PROCESSES:
            return True
    return False


def get_source():
    for hwnd, title in enum_windows():
        low = title.lower()
        if any(m in low for m in MARKERS) and process_name(hwnd) in BROWSER_PROCESSES:
            return "браузер"
    return "десктоп"


YM_CLIENT = None


def _dpapi(mode, blob):
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.c_void_p)]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buffer = ctypes.create_string_buffer(blob, len(blob))
    blob_in = DATA_BLOB(len(blob), ctypes.cast(buffer, ctypes.c_void_p))
    blob_out = DATA_BLOB()
    if mode == "encrypt":
        ok = crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        )
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_encrypt(text):
    return _dpapi("encrypt", text)


def _dpapi_decrypt(blob):
    return _dpapi("decrypt", blob)


def _read_token():
    if os.path.isfile(YM_TOKEN_FILE):
        try:
            with open(YM_TOKEN_FILE, "rb") as f:
                return _dpapi_decrypt(f.read()).decode("utf-8")
        except Exception:
            return None
    legacy = os.path.join(os.path.dirname(__file__), "ym_token.txt")
    if os.path.isfile(legacy):
        try:
            with open(legacy, encoding="utf-8") as f:
                token = f.read().strip() or None
            if token:
                _write_token(token)
                os.remove(legacy)
            return token
        except Exception:
            return None
    return None


def _write_token(token):
    with open(YM_TOKEN_FILE, "wb") as f:
        f.write(_dpapi_encrypt(token.encode("utf-8")))


def _notify_auth(url, code):
    try:
        with open(AUTH_HINT_FILE, "w", encoding="utf-8") as f:
            f.write("url=%s\ncode=%s\n" % (url, code))
    except Exception:
        pass
    try:
        import webbrowser

        webbrowser.open(url)
    except Exception:
        pass
    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            "Авторизация Яндекс Музыки\n\nОткрой ссылку и введи код:\n%s\n\nКод: %s"
            % (url, code),
            "Yandex Music",
            0x40,
        )
    except Exception:
        pass


def _auth_ym():
    try:
        from yandex_music import Client as ClientCls
    except Exception:
        return None
    token = _read_token()
    if not token:
        def on_code(dc):
            log("Авторизация: %s код %s" % (dc.verification_url, dc.user_code))
            _notify_auth(dc.verification_url, dc.user_code)

        try:
            oauth = ClientCls().device_auth(on_code=on_code, timeout=YM_AUTH_TIMEOUT)
            token = oauth.access_token
            _write_token(token)
            try:
                os.remove(AUTH_HINT_FILE)
            except Exception:
                pass
        except Exception as exc:
            log("Авторизация не удалась: %s" % exc)
            return None
    try:
        client = ClientCls(token)
        client.init()
        return client
    except Exception as exc:
        log("Токен не принят: %s" % exc)
        return None


def _auth_thread():
    global YM_CLIENT
    YM_CLIENT = _auth_ym()
    log("Яндекс клиент: %s" % ("готов" if YM_CLIENT else "нет"))


threading.Thread(target=_auth_thread, daemon=True).start()


def _cache_get(key):
    entry = COVER_CACHE.get(key)
    if not entry:
        return None
    stored_at, info = entry
    if info.get("ym_pending") and YM_CLIENT is not None:
        return None
    if info.get("cover") or time.time() - stored_at < 120:
        return info
    return None


def _cache_put(key, info):
    COVER_CACHE[key] = (time.time(), info)


def _avatar_url(artist_obj):
    if artist_obj is None:
        return None
    cover = getattr(artist_obj, "cover", None)
    uri = getattr(cover, "uri", None) if cover is not None else None
    if not uri:
        uri = getattr(artist_obj, "og_image", None) or getattr(artist_obj, "op_image", None)
    if not uri:
        return None
    if not uri.startswith("http"):
        uri = "https://" + uri
    return uri.replace("%%", "400x400")


def _pick_artist(artists, artist):
    items = list(artists or [])
    if not items:
        return None
    needle = (artist or "").strip().lower()
    if needle:
        for item in items:
            name = (item.name or "").strip().lower()
            if name and (name == needle or name in needle):
                return item
    return items[0]


def _cover_from_ym(artist, title):
    client = YM_CLIENT
    if client is None:
        return None, None, None
    for query in ("%s %s" % (artist, title), title):
        try:
            res = client.search(query, type_="track")
        except Exception:
            continue
        block = getattr(res, "tracks", None)
        tracks = list(getattr(block, "results", None) or [])[:10]
        if not tracks:
            continue
        pick = None
        for item in tracks:
            names = [a.name.lower() for a in (item.artists or [])]
            if artist.lower() in names:
                pick = item
                break
        if pick is None:
            pick = tracks[0]
        cover = None
        if pick.cover_uri:
            cover = "https://" + pick.cover_uri.replace("%%", "600x600")
        url = None
        albums = pick.albums or []
        if albums:
            url = "https://music.yandex.ru/album/%s/track/%s" % (
                albums[0].id,
                pick.id,
            )
        artist_img = None
        if ARTIST_AVATAR_ENABLED:
            artist_obj = _pick_artist(pick.artists, artist)
            artist_img = _avatar_url(artist_obj)
            if artist_img is None and artist_obj is not None and getattr(artist_obj, "id", None):
                try:
                    full = client.artists([artist_obj.id])
                    if full:
                        artist_img = _avatar_url(full[0])
                except Exception:
                    artist_img = None
        if cover:
            return cover, url, artist_img
        if url or artist_img:
            return None, url, artist_img
    return None, None, None


def _fetch_json(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def _cover_from_itunes(artist, title):
    for term in ("%s %s" % (artist, title), title):
        try:
            data = _fetch_json(
                "https://itunes.apple.com/search?%s"
                % urlencode({"term": term, "entity": "song", "limit": 1}),
                8,
            )
        except Exception:
            continue
        results = data.get("results") or []
        if not results:
            continue
        art = results[0].get("artworkUrl100") or results[0].get("artworkUrl60")
        if art:
            return art.replace("60x60", "600x600"), results[0].get("trackViewUrl")
    return None, None


def _cover_from_deezer(artist, title):
    try:
        data = _fetch_json(
            "https://api.deezer.com/search?%s"
            % urlencode({"q": "%s %s" % (artist, title), "limit": 1}),
            6,
        )
    except Exception:
        return None, None
    tracks = data.get("data") or []
    if not tracks:
        return None, None
    first = tracks[0]
    return (first.get("album") or {}).get("cover_xl"), first.get("link")


async def track_info(title, artist):
    key = (artist.lower(), title.lower())
    cached = _cache_get(key)
    if cached is not None:
        return cached

    info = {"cover": None, "listen_url": None, "artist_img": None,
            "ym_pending": YM_COVER_ENABLED and YM_CLIENT is None}

    if YM_COVER_ENABLED:
        cover, url, artist_img = _cover_from_ym(artist, title)
        if cover:
            info["cover"] = cover
        if url:
            info["listen_url"] = url
        if artist_img:
            info["artist_img"] = artist_img

    if info["cover"] is None and ITUNES_COVER_ENABLED:
        cover, url = _cover_from_itunes(artist, title)
        if cover:
            info["cover"] = cover
        if url and not info["listen_url"]:
            info["listen_url"] = url

    if info["cover"] is None and DEEZER_COVER_ENABLED:
        cover, url = _cover_from_deezer(artist, title)
        if cover:
            info["cover"] = cover
        if url and not info["listen_url"]:
            info["listen_url"] = url

    if info["listen_url"] is None:
        info["listen_url"] = "https://music.yandex.ru/search?text=" + quote(
            "%s %s" % (artist, title)
        )

    _cache_put(key, info)
    return info


def _read_stats():
    try:
        with open(STATS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _write_stats(data):
    try:
        tmp = STATS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, STATS_FILE)
    except Exception:
        pass


def load_counters():
    stats = _read_stats()
    today = time.strftime("%Y-%m-%d")
    counters = stats.get("counters") or {}
    if counters.get("date") != today:
        counters = {"date": today, "tracks": 0}
        stats["counters"] = counters
        _write_stats(stats)
    return counters


def bump_counter():
    stats = _read_stats()
    today = time.strftime("%Y-%m-%d")
    counters = stats.get("counters") or {}
    if counters.get("date") != today:
        counters = {"date": today, "tracks": 0}
    counters["tracks"] = int(counters.get("tracks", 0)) + 1
    stats["counters"] = counters
    _write_stats(stats)
    return counters["tracks"]


def _span_seconds(value):
    if value is None:
        return None
    if hasattr(value, "total_seconds"):
        return value.total_seconds()
    if hasattr(value, "duration"):
        return value.duration / 10_000_000.0
    return None


def track_timing(session):
    if not TIMER_ENABLED:
        return 0.0, 0.0
    try:
        tl = session.get_timeline_properties()
        pos = _span_seconds(getattr(tl, "position", None))
        end = _span_seconds(getattr(tl, "end_time", None))
        if pos is None or end is None or end <= 0:
            return 0.0, 0.0
        return pos, end
    except Exception:
        return 0.0, 0.0


async def session_media(session):
    try:
        props = await session.try_get_media_properties_async()
        title = (props.title or "").strip()
        artist = (props.artist or "").strip()
        if not title:
            return None
        info = session.get_playback_info()
        pos_s, dur_s = track_timing(session)
        return title, artist, info.playback_status, pos_s, dur_s
    except Exception:
        return None


async def find_track():
    try:
        mgr = await Manager.request_async()
        if mgr is None:
            return None
        sessions = list(mgr.get_sessions())
    except Exception:
        return None

    desktop = None
    browsers = []
    for session in sessions:
        aid = (session.source_app_user_model_id or "").lower()
        if aid == DESKTOP_APP_ID:
            desktop = session
        elif any(k in aid for k in BROWSER_MARKS):
            browsers.append(session)

    browser_active = bool(browsers) and yandex_tab_active()

    candidates = []
    if desktop is not None:
        candidates.append((desktop, None))
    if browser_active:
        for session in browsers:
            candidates.append((session, "браузер"))

    fallback = None
    for session, source in candidates:
        media = await session_media(session)
        if media is None:
            continue
        title, artist, status, pos_s, dur_s = media
        if source is None:
            source = "браузер" if browser_active else "десктоп"
        result = (title, artist, status, source, pos_s, dur_s)
        if status == PLAYING:
            return result
        if fallback is None:
            fallback = result
    return fallback


def format_time(seconds):
    seconds = int(max(seconds, 0))
    return "%d:%02d" % (seconds // 60, seconds % 60)


def progress_state(tracks_today):
    return "\u0441\u0435\u0433\u043e\u0434\u043d\u044f %d" % tracks_today


def build_activity(details, state, large_text, now, pos_s, dur_s, cover=None, buttons=None, artist_img=None):
    activity = dict(
        details=details[:128],
        state=state,
        large_text=large_text,
        activity_type=ActivityType.LISTENING,
        instance=False,
        start=int(now - pos_s),
    )
    if dur_s:
        activity["end"] = int(now + (dur_s - pos_s))
    if cover:
        activity["large_image"] = cover
    if artist_img:
        activity["small_image"] = artist_img
        activity["small_text"] = BRAND_TEXT
    elif BRAND_ASSET_UPLOADED:
        activity["small_image"] = BRAND_ASSET
        activity["small_text"] = BRAND_TEXT
    if buttons:
        activity["buttons"] = buttons
    return activity


def main():
    app_id = int(os.getenv("DISCORD_CLIENT_ID", APP_ID))
    rpc = Presence(app_id)
    attempts = 0
    while True:
        try:
            rpc.connect()
            break
        except Exception:
            if attempts % 12 == 0:
                log("Discord не найден, повторная попытка...")
            attempts += 1
            time.sleep(5)
    if attempts:
        log("Discord найден после %d попыток" % attempts)

    log("Rich Presence запущен. Слушаю Яндекс Музыку (Ctrl+C — выход)")
    last = None
    counted = None
    loop = asyncio.new_event_loop()
    tracks_today = load_counters().get("tracks", 0)
    counters_day = time.strftime("%Y-%m-%d")
    last_buttons = None
    last_cover = None
    last_artist_img = None
    last_ym_pending = False
    artist_retry_sig = None
    last_smtc_pos = 0.0
    anchor_wall = 0.0
    anchor_pos = 0.0
    anchor_dur = 0.0

    while True:
        try:
            now_date = time.strftime("%Y-%m-%d")
            if now_date != counters_day:
                counters_day = now_date
                tracks_today = load_counters().get("tracks", 0)

            result = loop.run_until_complete(find_track())
            playing = False
            title = ""
            artist = ""
            source = ""
            pos_s = 0.0
            dur_s = 0.0
            if result is not None:
                title, artist, status, source, pos_s, dur_s = result
                playing = status == PLAYING and bool(title)

            if playing:
                signature = (title, artist)
                now = time.time()
                display = (f"{artist} — {title}" if artist else title)[:128]
                large_text = (
                    f"{BRAND_TEXT} • Яндекс Музыка • {source}"
                    if BRAND_TEXT
                    else f"Яндекс Музыка • {source}"
                )
                state = progress_state(tracks_today)

                if signature != last:
                    restarted = (
                        signature == counted and pos_s < 3 and last_smtc_pos > 5
                    )
                    if signature != counted or restarted:
                        tracks_today = bump_counter()
                        counted = signature
                        if restarted:
                            log("Повтор трека: %s" % display)
                    state = progress_state(tracks_today)
                    anchor_wall = now
                    anchor_pos = pos_s
                    anchor_dur = dur_s
                    last_smtc_pos = pos_s

                    info = loop.run_until_complete(track_info(title, artist))
                    last_cover = None
                    if info.get("cover"):
                        last_cover = info["cover"]
                    last_artist_img = info.get("artist_img")
                    last_ym_pending = bool(info.get("ym_pending"))
                    if last_artist_img:
                        artist_retry_sig = signature
                    if BUTTONS_ENABLED:
                        last_buttons = []
                        if info.get("listen_url"):
                            last_buttons.append(
                                {
                                    "label": YANDEX_BUTTON_LABEL[:32],
                                    "url": info["listen_url"][:512],
                                }
                            )
                        last_buttons.append(
                            {
                                "label": ABOUT_BUTTON_LABEL[:32],
                                "url": ABOUT_BUTTON_URL[:512],
                            }
                        )

                    rpc.update(
                        **build_activity(
                            display,
                            state,
                            large_text,
                            now=now,
                            pos_s=pos_s,
                            dur_s=dur_s,
                            cover=last_cover,
                            buttons=last_buttons,
                            artist_img=last_artist_img,
                        )
                    )
                    log(
                        f"Трек: {display} | обложка: "
                        f"{'есть' if last_cover else 'нет'} | "
                        f"ава: {'есть' if last_artist_img else 'нет'} | "
                        f"{format_time(pos_s)}/{format_time(dur_s)}"
                    )
                    last = signature
                elif (
                    last_artist_img is None
                    and last_ym_pending
                    and YM_CLIENT is not None
                    and artist_retry_sig != signature
                ):
                    artist_retry_sig = signature
                    info = loop.run_until_complete(track_info(title, artist))
                    last_ym_pending = bool(info.get("ym_pending"))
                    if info.get("artist_img"):
                        last_artist_img = info["artist_img"]
                        rpc.update(
                            **build_activity(
                                display,
                                state,
                                large_text,
                                now=now,
                                pos_s=pos_s,
                                dur_s=dur_s,
                                cover=last_cover,
                                buttons=last_buttons,
                                artist_img=last_artist_img,
                            )
                        )
                        log("Ава артиста: %s" % display)
                elif dur_s and abs(pos_s - last_smtc_pos) > 3:
                    if pos_s < 3 and last_smtc_pos > 5:
                        tracks_today = bump_counter()
                        counted = signature
                        state = progress_state(tracks_today)
                        log("Повтор трека: %s" % display)
                    anchor_wall = now
                    anchor_pos = pos_s
                    last_smtc_pos = pos_s
                    rpc.update(
                        **build_activity(
                            display,
                            state,
                            large_text,
                            now=now,
                            pos_s=pos_s,
                            dur_s=dur_s,
                            cover=last_cover,
                            buttons=last_buttons,
                            artist_img=last_artist_img,
                        )
                    )
                    log(f"Перемотка: {format_time(pos_s)}/{format_time(dur_s)}")
            else:
                if last is not None:
                    try:
                        rpc.clear()
                        log("Пауза / трек не найден")
                    except Exception:
                        pass
                    last = None
                    last_buttons = None
                    last_cover = None
                    last_artist_img = None
                    last_ym_pending = False

            time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            log("Ошибка: %s" % exc)
            try:
                rpc.close()
            except Exception:
                pass
            try:
                rpc.connect()
                last = None
            except Exception:
                pass
            time.sleep(5)

    try:
        rpc.clear()
        rpc.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()