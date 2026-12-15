# Chess: Upgrader Edition

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational)](#download)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/kekkakkoke/chess-upgrader?label=release)](https://github.com/kekkakkoke/chess-upgrader/releases/latest)

**Chess: Upgrader Edition** — a self-contained Tkinter chess game with a
risk/reward piece upgrader, custom piece skins, four-player free-for-all,
Chess.com-style animations/sounds and encrypted room-code online play.
Windows and Linux clients can play together. No account is required.

> Русская версия документа ниже. The game UI is in Russian.

![Main screen](docs/screenshots/main.png)

## Возможности

- **Upgrader-режим:** поставь фигуру на риск, выбери цель и крути
  рулетку. Шанс зависит от ценности ставки и цели; провал уничтожает
  ставку. Неудачные взятия, кулдаун и настройки шансов.
- **Скины:** Chess.com Neo (загружается с Chess.com при первом запуске),
  встроенная «Классика», импорт ZIP/URL/папки и встроенный пиксельный
  редактор с удалением сохранённых скинов. Пользовательские скины лежат вне репозитория.
- **4-player free-for-all:** Classic Cross 14×14 и Grand Cross 16×16,
  четыре армии, ход по часовой, очки за взятия, мат/пат выбивает армию,
  серые фигуры остаются на доске, побеждает последняя армия. Стол
  открывается внутри главного окна, как редактор скинов, а не отдельным
  окном.
- **Онлайн по комнате:** код приглашения, подтверждение хостом,
  E2E-шифрование (AES-GCM) и подписи Ed25519. Публичный MQTT-релей,
  без своего сервера. 2 игрока и 4-player FFA.
- **Chess.com-style анимации:** плавный ход, рокировка, превращение,
  взятие. Стиль переключается в настройках; Duolingo/Discord паки
  запланированы.
- **Звуки:** ход, взятие, рокировка, шах, превращение, победа,
  поражение, ничья, запрещённый ход, уведомление. При первом запуске
  игра скачивает готовый Chess.com-пак WAV в пользовательские данные;
  в репозитории/релизе этих файлов нет. Если скачать не удалось,
  используются синтезированные WAV.
- **Chess.com-стиль:** верхняя панель с брендом и навигацией, тёмный
  шахматный фон, чистый сайдбар, золотой акцент апгрейдера.
- **Адаптивное окно:** resize, F11 fullscreen, масштаб UI 60–100%,
  настройки и оверлеи масштабируются вместе с окном.
- **Офлайн:** локальная игра, скины, редактор и настройки работают без
  интернета (скин Chess.com можно положить заранее).

## Download

Готовые сборки без Python — в разделе
[**Releases**](https://github.com/kekkakkoke/chess-upgrader/releases/latest):

| Платформа | Файл |
|---|---|
| Debian / Ubuntu amd64 | `chess-upgrader_1.2.0_amd64.deb` |
| Linux AppImage | `Chess-Upgrader-1.2.0-x86_64.AppImage` |
| Linux без FUSE | `chess-upgrader-1.2.0-linux-x86_64` |
| Windows 10/11 x64 | `ChessUpgrader-1.2.0-win64.exe` |

Внутри каждой сборки лежат Python, Tk, Pillow, paho-mqtt,
cryptography и скин Chess.com Neo. Для локальной игры ничего
доустанавливать не нужно. Для онлайн-игры нужен интернет.

Проверка скачанного файла:

```bash
sha256sum -c SHA256SUMS.txt
```

Подробности: [docs/STANDALONE.txt](docs/STANDALONE.txt).

## Запуск из исходников

Нужны Python 3.10+, Tkinter/Tcl-Tk 8.6+ и пакеты из
`requirements.txt`:

```bash
python3 -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python chess_upgrader.py
```

Linux: пакет Tk обязателен (`python3-tk` в Debian/Ubuntu, `tk` в
Arch/CachyOS, `python3-tkinter` в Fedora). Windows/macOS: Tk уже
входит в установщик python.org. Подробная установка по ОС:
[docs/INSTALL.txt](docs/INSTALL.txt).

## Онлайн-игра

1. Оба игрока запускают **одну и ту же версию** (1.2.0).
2. Главное окно → **СЕТЬ** (2P) или **4P → СЕТЕВАЯ ИГРА** (4P).
3. Один игрок вводит имя и нажимает **СОЗДАТЬ**. Появляется код вида
   `TURC-6JNA-H74E`; передайте его другу.
4. Друг вводит имя и код, нажимает **ВОЙТИ**.
5. Хост видит запрос и нажимает **ПРИНЯТЬ**.
6. Когда все места заняты, хост нажимает **НАЧАТЬ ИГРУ**.
   2P: хост — белые, гость — чёрные. 4P: хост — красные, далее
   синие/жёлтые/зелёные по порядку принятия.

Код комнаты — это приглашение; не публикуйте его. Хост может
отклонить неизвестный запрос. Аккаунты, email и пароли не
используются. Повторное нажатие **СЕТЬ** открывает статус комнаты
с кнопкой **ВЫЙТИ ИЗ СЕТИ**.

### Безопасность

- Содержимое комнаты шифруется **AES-GCM**, каждое сообщение
  подписано **Ed25519**.
- MQTT-брокер видит только хеш комнаты, шифротекст, размеры и время
  сообщений; имена и ходы ему недоступны.
- Хост подтверждает вход вручную.
- Релей — публичный HiveMQ (`broker.hivemq.com:8883`, TLS). Это
  бесплатно и без регистрации, но без SLA. Сетевой оператор всё равно
  видит IP-адреса и метаданные подключения; E2E скрывает содержимое,
  но не факт игры.
- Клиент считается доверенным: подменённый клиент или слабый код
  комнаты выходят за рамки модели. Используйте приватный код и
  принимайте только знакомых.
- Хост — логический арбитр, но не отдельный сервер: порты не
  открываются. Если хост выходит, комната останавливается (переноса
  хоста пока нет).

Архитектура и модель угроз: [docs/ONLINE.md](docs/ONLINE.md).

## 4-player free-for-all

![Four-player board](docs/screenshots/four-player.png)

- **Classic Cross 14×14** — 160 клеток: центр 8×8 + четыре крыла по 3 ряда.
- **Grand Cross 16×16** — увеличенная карта.
- Четыре армии: красные, синие, жёлтые, зелёные; ход по часовой.
- Пешки идут к центру и превращаются на 8-й линии своего направления;
  двойной ход, en passant, рокировка.
- Мат или пат выбивает армию; её фигуры остаются серыми, неподвижными,
  но их можно взять.
- Очки: пешка 1, конь 3, слон 5, ладья 5, ферзь 9; мат/пат +20.
  Побеждает последняя армия.
- Настройки в 4P-окне: карта, авто-ферзь, очки, рокировка, двойной ход
  пешки, en passant. В сети настройки задаёт хост.

Правила и ограничения: [docs/FOUR_PLAYER.md](docs/FOUR_PLAYER.md).

## Скриншоты

| | |
|---|---|
| ![Animation](docs/screenshots/animation.png) | ![Settings](docs/screenshots/settings.png) |
| Анимация хода | Настройки звука/анимаций |
| ![Online room](docs/screenshots/online-room.png) | ![Four-player](docs/screenshots/four-player.png) |
| Комната по коду | 4-player Classic/Grand Cross в главном окне |

![Удаление скина](docs/screenshots/editor-delete.png)

Удаление пользовательского скина прямо в редакторе (встроенные
Classic и Chess.com Neo защищены).

## Управление

- ЛКМ — выбрать фигуру/клетку.
- `Esc` — закрыть оверлей, выйти из fullscreen, отменить превращение.
- `F11` — fullscreen.
- Настройки → **Масштаб интерфейса** 60–100%.
- В 4P-окне кнопка **Карта** переключает Classic/Grand Cross; **Новая
  партия** сбрасывает стол.

## Тесты

```bash
python test_engine.py
```

Проверяются perft (start depth 4 = 197281, Kiwipete depth 3 = 97862),
правила шахмат, апгрейдер, кулдауны, 4P-ходы/превращение/рокировка/
en passant/шах/выбывание/сериализация. Тестам не нужен дисплей; нужен
Tkinter (модуль импортируется) и опционально Pillow/paho/cryptography.

CI: [.github/workflows/tests.yml](.github/workflows/tests.yml).

## Сборка standalone

```bash
cd packaging
./build_linux.sh        # onefile + .deb + AppImage
```

Windows: `packaging/build_windows.ps1` (PowerShell, Python 3.10+).
PyInstaller `--onefile`; внутрь добавляются Tk, Pillow, paho-mqtt,
cryptography и папка `chesscom_neo`. Подробности:
[docs/PACKAGING.md](docs/PACKAGING.md).

## Структура репозитория

```
chess_upgrader.py          игра (один файл)
test_engine.py             движковые тесты
requirements.txt           Pillow, paho-mqtt, cryptography
pyproject.toml             пакетные метаданные и console-script
README.md
LICENSE                    MIT для кода
NOTICE                     сторонние компоненты и товарные знаки
CHANGELOG.md
CONTRIBUTING.md           как помочь проекту
docs/
  INSTALL.txt              установка по ОС
  STANDALONE.txt           standalone-сборки
  ONLINE.md                сетевой протокол и безопасность
  FOUR_PLAYER.md           правила 4P
  PACKAGING.md             сборка
  social-preview.png       превью репозитория
  screenshots/
packaging/
  build_linux.sh
  build_windows.ps1
  AppRun
  chess-upgrader.desktop
  chess-upgrader.png/.ico
.github/workflows/tests.yml
```

## Ограничения 1.2.0

- Только free-for-all; команды и часы не реализованы.
- Две карты (Classic/Grand Cross), не все 15 карт 4playerchess.plus.
- Нет режимов на 3/5/6+ игроков, ботов и случайного лобби — только
  приглашение по коду.
- Нет переноса хоста; публичный релей без SLA.
- 4P — классические FFA-шахматы; апгрейдер остаётся в 2P-режиме.
- Звуки Chess.com скачиваются при первом запуске в данные пользователя,
  а не лежат в репозитории; права на них принадлежат Chess.com. Анимации
  нарисованы самостоятельно на Tk canvas. См. NOTICE.
- macOS `.app` не собран (PyInstaller не кросс-компилирует macOS с
  Linux); исходник запускается на macOS.

## Roadmap

- [ ] Команды 2v2 и таймеры.
- [ ] Остальные карты/форматы 4playerchess.plus (3/5/6+).
- [ ] Duolingo и Discord animation packs.
- [ ] Перенос хоста и восстановление комнаты.
- [ ] Опциональный Firebase/Supabase-релей.
- [ ] macOS `.app`.

## Сторонние компоненты и товарные знаки

Код игры — MIT. Скин **Chess.com Neo** не входит в репозиторий: игра
скачивает его с Chess.com при первом запуске (или вы кладёте набор
вручную). Права на скин, имя и товарные знаки Chess.com принадлежат
Chess.com; проект не связан с Chess.com и не одобрен ими. Ссылки на
4playerchess.plus — вдохновение для правил; код/карты/ассеты сайта не
копировались. Синтезированные звуки и анимации — оригинальные.
Подробнее: [NOTICE](NOTICE).

## Лицензия

[MIT](LICENSE) © 2026 kekkakkoke. Сторонние компоненты сохраняют свои
лицензии (см. [NOTICE](NOTICE)).
