import ctypes
import os
import subprocess
import sys
import time

OWN = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(OWN, "ym_rpc.py")
TARGET_APPS = ("яндекс музыка.exe", "yandexmusic.exe", "yandexmusicbrowser.exe")
POLL_SECONDS = 3
GRACE_SECONDS = 20
LOG_FILE = os.path.join(OWN, "ym_watcher.log")


def log(message):
    try:
        if os.path.isfile(LOG_FILE) and os.path.getsize(LOG_FILE) > 128 * 1024:
            os.replace(LOG_FILE, LOG_FILE + ".1")
    except Exception:
        pass
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except Exception:
        pass

TH32CS_SNAPPROCESS = 0x00000002
CREATE_NO_WINDOW = 0x08000000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def running_process_names():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        return []
    names = []
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while ok:
        try:
            names.append(entry.szExeFile.lower())
        except Exception:
            pass
        ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return names


def app_running():
    names = running_process_names()
    return any(name in TARGET_APPS for name in names)


def main():
    child = None
    app_was_running = False
    gone_since = None
    while True:
        try:
            running = app_running()
            if running and (child is None or child.poll() is not None):
                if child is not None:
                    log("ym_rpc.py завершился (code=%r), перезапускаю" % child.returncode)
                log("Яндекс Музыка запущена, стартую ym_rpc.py")
                child = subprocess.Popen(
                    [sys.executable, MAIN],
                    cwd=OWN,
                    creationflags=CREATE_NO_WINDOW,
                )
                app_was_running = True
                gone_since = None
            elif not running and child is not None and child.poll() is None:
                if gone_since is None:
                    gone_since = time.time()
                elif time.time() - gone_since >= GRACE_SECONDS:
                    log("Яндекс Музыка закрыта, останавливаю ym_rpc.py")
                    child.terminate()
                    child = None
                    gone_since = None
            elif running and gone_since is not None:
                gone_since = None
            time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            log("Ошибка ватчера: %s" % exc)
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()