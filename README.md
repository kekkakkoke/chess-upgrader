# Chess: Upgrader Edition

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-informational)](#download)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/kekkakkoke/chess-upgrader?label=release)](https://github.com/kekkakkoke/chess-upgrader/releases/latest)

**Chess: Upgrader Edition** — a self-contained Tkinter chess game with a
risk/reward piece upgrader, custom piece skins, 3–5 player free-for-all,
Chess.com-style animations/sounds and encrypted room-code online play.
Windows and Linux clients can play together. No account is required.

> Русская версия документа ниже. The game UI is in Russian.

![Main screen](docs/screenshots/main.png)

## Возможности

- **Upgrader-режим:** поставь фигуру на риск, выбери цель и крути
  рулетку. Шанс зависит от ценности ставки и цели; провал уничтожает
  ставку. Неудачные взятия, кулдаун и настройки шансов.
- **Тайм-стоп (2 игрока, по умолчанию выключен):** после четырёх
  обычных ходов король может остановить время и сделать два хода
  подряд. Каждые два хода без использования способности добавляют ещё
  один ход (4 → 2, 6 → 3, 8 → 4, …). Заряд сбрасывается после
  активации. Работает с ходами, взятиями, провалами взятий и
  апгрейдером; в сети настройкой управляет хост.
- **Скины:** Chess.com Neo, **Duolingo** и шесть наборов **Chess in
  the Park** (Default, Fantasy, Phoenix Star, Pirate, Sci-Fi, Wafer),
  «Классика», импорт ZIP/URL/папки и пиксельный редактор с удалением
  сохранённых скинов. У каждого набора своя палитра доски — зелёная
  Park, серо-белая Duolingo, лавандовая Fantasy, тёмно-фиолетовая
  Phoenix, песочная Pirate, тёмно-синяя Sci-Fi, розовая Wafer. Арт
  Park/Duolingo — сторонние ассеты из публичной активности Discord,
  не MIT; в репозитории их нет, они входят в релиз и `park_skins.zip`.
- **3–5 игроков, 19 карт:** Classic/Grand/Compact/Mini Cross,
  Open Court, United Front 16×8, Deep Front 16×10, Broad Front 24×10,
  Center Court, Four Corners, Corner Kings, Twin Queens, Octagon Cross,
  Hexagon Cross; 3P Classic/Compact и 5P Fortress/Stronghold/Citadel.
  Четыре армии по часовой (плюс фиолетовая в центре у 5P), очки за
  взятия, мат/пат выбивает армию, серые фигуры остаются на доске,
  побеждает последняя армия. Карта выбирается в отдельном окне,
  сгруппированном по числу игроков. Стол открывается внутри главного
  окна, как редактор скинов.
- **Онлайн по комнате:** код приглашения, подтверждение хостом,
  E2E-шифрование (AES-GCM) и подписи Ed25519. Публичный MQTT-релей,
  без своего сервера. 2 игрока и FFA на 3–5 игроков. `hello`/лобби/
  старт повторяются до подтверждения, поэтому потерянное сообщение
  брокера не оставляет комнату в вечном ожидании; код копируется
  Ctrl+C и вставляется Ctrl+V. В лобби есть E2E-чат с быстрыми
  фразами Chess.com (GG, Good game, Nice move, Thanks, Rematch? и
  другие) и эмодзи; после старта чат открывается через СЕТЬ → ЧАТ.
- **Анимации:** плавный ход, рокировка, превращение, взятие. В
  настройках три пака: Chess.com (плавный 150 мс cubic), Duolingo
  (230 мс overshoot) и Chess in the Park (200 мс quad). Взятая фигура
  остаётся на доске до приземления ходящей; цвет искры зависит от пака.
  При перетаскивании фигура приподнимается, растёт и получает тень, а
  после отпускания летит от точки сброса в целевую клетку; неверный
  сброс возвращает её назад. Сила подъёма/пружинистость зависят от пака.
  Смена пака слышна сразу по звуку-сэмплу.
- **Звуки:** ход, взятие, рокировка, шах, превращение, победа,
  поражение, ничья, запрещённый ход, уведомление. В настройках четыре
  пака: Chess.com, Duolingo, Chess in the Park и оригинальный «Синтез».
  Duolingo/Park WAV генерируются локально; Chess.com-пак скачивается при
  первом выборе в пользовательские данные и не входит в
  репозиторий/релиз. Если скачать не удалось, остаётся синтез.
- **Скин противника в сети:** в 2P доска и аватары рисуют вашу сторону
  вашим скином, а сторону соперника — его скином. В 4P в ростере видны
  имя пака и мини-король каждого игрока. Смена скина в комнате
  транслируется остальным.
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
| Debian / Ubuntu amd64 | `chess-upgrader_1.7.0_amd64.deb` |
| Linux AppImage | `Chess-Upgrader-1.7.0-x86_64.AppImage` |
| Linux без FUSE | `chess-upgrader-1.7.0-linux-x86_64` |
| Windows 10/11 x64 | `ChessUpgrader-1.7.0-win64.exe` |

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

1. Оба игрока запускают **одну и ту же версию** (1.7.0).
2. Главное окно → **СЕТЬ** (2P) или **3–5 ИГРОКОВ → СЕТЕВАЯ ИГРА**.
3. Один игрок вводит имя и нажимает **СОЗДАТЬ**. Появляется код вида
   `TURC-6JNA-H74E`; скопируйте его кнопкой или Ctrl+C и передайте
   другу. Ctrl+V вставляет код в поле.
4. Друг вводит имя и код, нажимает **ВОЙТИ**.
5. Хост видит запрос и нажимает **ПРИНЯТЬ**.
6. Когда все места заняты, хост нажимает **НАЧАТЬ ИГРУ**.
   2P: хост — белые, гость — чёрные. 3–5P: хост — красные, далее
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

## 3–5-player free-for-all

![Four-player board](docs/screenshots/four-player.png)

- **19 карт:** 4P — Classic Cross 14×14, Grand Cross 16×16, Compact
  Cross 12×12, Mini Cross 11×11, Open Court 14×14, United Front 16×8,
  Deep Front 16×10, Broad Front 24×10, Center Court 8×8, Four Corners
  8×8, Corner Kings 8×8, Twin Queens 14×14, Octagon Cross 24×24,
  Hexagon Cross 24×16. 3P — Classic/Compact Cross 3P (третье крыло
  открыто для фланговых манёвров). 5P — Fortress 16×16, Stronghold
  18×18, Citadel 18×18 (пятая армия в центре).
- Армии: красные, синие, жёлтые, зелёные; в 5P добавляются фиолетовые.
  Ход по порядку мест; 3P — красные → синие → жёлтые.
- У каждой карты свои линии превращения, направления пешек и рокировки;
  Twin Queens добавляет ферзей и ямы, 5P-центр превращает пешки вверх.
- Двойной ход, en passant, рокировка (где разрешена картой).
- Мат или пат выбивает армию; её фигуры остаются серыми, неподвижными,
  но их можно взять.
- Очки: пешка 1, конь 3, слон 5, ладья 5, ферзь 9; мат/пат +20.
  Побеждает последняя армия.
- Карта выбирается в окне выбора карт; настройки: авто-ферзь, очки,
  рокировка, двойной ход пешки, en passant. В сети карту и настройки
  задаёт хост.

Правила и ограничения: [docs/FOUR_PLAYER.md](docs/FOUR_PLAYER.md).

## Скриншоты

| | |
|---|---|
| ![Park skins](docs/screenshots/main.png) | ![Duolingo](docs/screenshots/skins.png) |
| Chess in the Park: коралловые/зелёные фигуры | Duolingo: серо-голубые и графитовые |
| ![Settings](docs/screenshots/settings.png) | ![Map picker](docs/screenshots/maps.png) |
| Паки звука и анимаций | Выбор из 19 карт |
| ![Five-player](docs/screenshots/five-player.png) | ![Online room](docs/screenshots/online-room.png) |
| 5P Fortress: пятая армия в центре | Комната по коду |

![Удаление скина](docs/screenshots/editor-delete.png)

Удаление пользовательского скина прямо в редакторе (встроенные
Classic и Chess.com Neo защищены).

## Управление

- ЛКМ — выбрать фигуру/клетку.
- **Зажать ЛКМ на фигуре и перетащить** на клетку — ход drag-and-drop
  (работает в 2P и 3–5P, в сети — на своём ходу). Фигура поднимается с
  тенью, летит от точки отпускания в клетку; неверный сброс плавно
  возвращает её на исходную клетку и оставляет выбранной.
- `Esc` — закрыть оверлей, выйти из fullscreen, отменить превращение.
- `F11` — fullscreen.
- Настройки → **Тайм-стоп (2 игрока)** — включить способность.
  В боковой панели появится кнопка **ОСТАНОВИТЬ ВРЕМЯ** и заряд 0/4.
- Настройки → **Масштаб интерфейса** 60–100%.
- В окне 3–5P кнопка **Карта** открывает выбор из 19 карт; **Новая
  партия** сбрасывает стол.

## Тесты

```bash
python test_engine.py
```

Проверяются perft (start depth 4 = 197281, Kiwipete depth 3 = 97862),
правила шахмат, апгрейдер, кулдауны, 3–5P-ходы/превращение/рокировка/
en passant/шах/выбывание/сериализация, а также все 19 карт. Тестам не нужен дисплей; нужен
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
  FOUR_PLAYER.md           правила 3–5P и карты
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

## Ограничения 1.7.0

- Только free-for-all; команды и часы не реализованы.
- 19 карт из 36; нет 6/8/10/12 игроков и особых карт Breach/Nexus.
- Нет ботов и случайного лобби — только приглашение по коду.
- Нет переноса хоста; публичный релей без SLA.
- 3–5P — классические FFA-шахматы; апгрейдер и тайм-стоп остаются в
  2P-режиме. Чат работает в 2P и 3–5P комнатах.
- Звуки Chess.com скачиваются при первом запуске в данные пользователя,
  а не лежат в репозитории; права на них принадлежат Chess.com. Анимации
  нарисованы самостоятельно на Tk canvas. Звуки Duolingo/Park —
  оригинальный синтез. Скины Park/Duolingo — сторонний арт из публичной
  активности Discord; права принадлежат владельцам, не MIT. См. NOTICE.
- macOS `.app` не собран (PyInstaller не кросс-компилирует macOS с
  Linux); исходник запускается на macOS.

## Roadmap

- [ ] Команды 2v2 и таймеры.
- [x] 19 карт для 3/4/5 игроков (включая прямоугольные и 5P-центр).
- [ ] Форматы 6/8/10/12 игроков и карты Breach/Nexus.
- [x] Duolingo и Chess in the Park паки скинов, звуков и анимаций.
- [x] Тайм-стоп, E2E-чат с быстрыми фразами и новый значок.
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
Скины Duolingo/Park — сторонние ассеты; проект не аффилирован с Duolingo
или Discord.
Подробнее: [NOTICE](NOTICE).

## Лицензия

[MIT](LICENSE) © 2026 kekkakkoke. Сторонние компоненты сохраняют свои
лицензии (см. [NOTICE](NOTICE)).
