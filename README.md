# ym-discord-rpc

Rich Presence для Яндекс Музыки в Discord: в профиле показывается трек, который сейчас играет, обложка, таймер, кнопки и аватарка артиста в углу обложки.

## Что умеет

- Берёт трек из Windows SMTC: работает и с десктопным приложением Яндекс Музыки, и со вкладкой в браузере (Chrome, Edge, Firefox, Opera, Яндекс Браузер).
- Обложка трека: Яндекс Музыка → iTunes → Deezer.
- Аватарка артиста в кружке в правом нижнем углу обложки (Discord сам резолвит внешний URL через `/applications/{id}/external-assets`).
- Таймер трека, кнопки «Слушать» (ссылка на трек) и «Про Хс».
- Счётчик прослушанных треков за день (`ym_stats.json`) и логи с ротацией.
- Ватчер: поднимает RPC, когда запущена Яндекс Музыка, и останавливает, когда она закрыта.

## Требования

- Windows 10/11.
- Запущенный Discord Desktop.
- Python 3.10+ (тестировалось на 3.14).
- Яндекс Музыка: десктоп-приложение или вкладка с музыкой в браузере.

## Установка

```powershell
git clone https://github.com/XClol-xc/ym-discord-rpc.git
cd ym-discord-rpc
py -3 -m pip install -r requirements.txt
py -3 ym_rpc.py
```

При первом запуске откроется браузер со ссылкой и кодом подтверждения — войди в Яндекс-аккаунт и введи код. Токен сохранится в `ym_token.enc`, зашифрованный через DPAPI (привязан к твоему пользователю Windows, на другом ПК не откроется — там нужна своя авторизация).

## Автозапуск

```powershell
powershell -ExecutionPolicy Bypass -File .\install_watcher.ps1
```

Ватчер прописывается в автозагрузку Windows и следит за процессом Яндекс Музыки. Выключить автозапуск:

```powershell
powershell -ExecutionPolicy Bypass -File .\remove_watcher.ps1
```

## Настройка

Всё в константах вверху `ym_rpc.py`:

- `APP_ID` — ID приложения Discord (Rich Presence).
- `ARTIST_AVATAR_ENABLED` — аватарка артиста в кружке.
- `BRAND_TEXT`, `BRAND_ASSET`, `BRAND_ASSET_UPLOADED` — подпись и запасной бейдж.
- `BUTTONS_ENABLED`, `YANDEX_BUTTON_LABEL`, `ABOUT_BUTTON_LABEL`, `ABOUT_BUTTON_URL` — кнопки.
- `TIMER_ENABLED`, `YM_COVER_ENABLED`, `ITUNES_COVER_ENABLED`, `DEEZER_COVER_ENABLED` — источники обложек и таймер.

Если Discord перестанет показывать аватарку артиста, можно залить `xc_badge.png` в Discord Developer Portal → своё приложение → Rich Presence → Art Assets под именем `xc_badge` и включить `BRAND_ASSET_UPLOADED = True` — тогда в кружке будет бейдж.

## Какие файлы не в репозитории

Генерируются при запуске и перечислены в `.gitignore`:

- `ym_token.enc`, `ym_auth.txt` — токен и временный файл авторизации;
- `ym_stats.json` — счётчик треков;
- `*.log`, `*.log.1` — логи RPC и ватчера;
- `__pycache__/`, `*.bak*`.

## Как это работает

- `ym_rpc.py` читает текущий трек через Windows SMTC (`winrt`), ищет обложку и аватарку артиста через API Яндекс Музыки (с фолбэками на iTunes и Deezer) и отправляет активность в Discord через локальный IPC (`pypresence`).
- `ym_watcher.py` следит за процессом Яндекс Музыки и запускает/останавливает `ym_rpc.py`.

Это обычный Rich Presence через локальный Discord IPC, а не selfbot и не бот-аккаунт.

## Лицензия

[MIT](LICENSE)
