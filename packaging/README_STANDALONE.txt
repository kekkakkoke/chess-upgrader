CHESS: UPGRADER EDITION — STANDALONE BUILDS
==========================================

Version: 1.7.0
Date:    2026-12-15

These files are self-contained: Python, Tkinter/Tcl-Tk, Pillow,
paho-mqtt, cryptography, Chess.com Neo and six Chess in the Park
piece sets plus a Duolingo-style set are bundled.
You do NOT need Python, pip, Pillow, internet or any separate assets
for local play. Online play needs internet, but no accounts.

Files in this folder:
  chess-upgrader_1.7.0_amd64.deb        Debian/Ubuntu amd64 package
  Chess-Upgrader-1.7.0-x86_64.AppImage  Linux x86_64 portable AppImage
  chess-upgrader-1.7.0-linux-x86_64     raw Linux x86_64 executable
  ChessUpgrader-1.7.0-win64.exe         Windows 10/11 x64 executable
  SHA256SUMS.txt                        checksums
  CHANGELOG.txt                         changes in this version
  chess-upgrader.png / .ico             application icon
  chess_upgrader.py                     source version (needs Python)
  requirements.txt / README_INSTALL.txt source install kit
  chesscom_neo_skin.zip                 offline Chess.com Neo skin
  park_skins.zip                        six Park sets + Duolingo (source runs)


WHAT CHANGED IN 1.7.0
---------------------
- New fun setting **Time Stop** (off by default, 2-player games):
  after four normal moves the king can stop time and play two moves
  in a row. Each further two moves without using it adds one extra
  consecutive move (4 -> 2, 6 -> 3, 8 -> 4, ...). Time stop works
  with moves, captures, failed captures and upgrader actions; the
  charge resets when used. Online, the host controls the setting.
- New encrypted **room chat** in the network lobby and in the
  in-game chat window (СЕТЬ -> ЧАТ). Chess.com-style quick phrases
  (GG, Good game, Good luck, Nice move, Well played, Thanks, Oops,
  Rematch?) and emoji. Messages are E2E encrypted, up to 300 chars.
- New flat app icon: a gold queen on a chessboard, replacing the
  knight-with-upgrader logo.
- Settings card is slightly taller for the Time Stop toggle.
- Includes all 1.6.1 drag pickup/drop, invalid-return and 4P
  duplicate-piece fixes, plus 1.6.0 network/room-code/skins/maps.


ONLINE PLAY — QUICK START
-------------------------
1. Both players need the same version 1.7.0 and internet.
2. One player opens СЕТЬ (or СЕТЕВАЯ ИГРА in the 4P window).
3. Enter a name and press СОЗДАТЬ. A room code such as
   `K7F2-Q9X4-M3AB` appears. Send it to a friend.
4. The friend enters the name and the code, presses ВОЙТИ, and waits.
5. The host sees a join request and presses ПРИНЯТЬ.
6. For 2 players the host presses НАЧАТЬ ИГРУ. For 3/4/5 players,
   wait until every seat is accepted, then press НАЧАТЬ ИГРУ.
7. The host is White (2P) or Red (3-5P); other players get the next
   colours in join order (5P adds Фиолетовые in the centre).

The room code is the invitation. Do not post it publicly. The host can
reject unknown requests. There is no account, email or password.

LEAVING: press СЕТЬ / СЕТЕВАЯ ИГРА again to open the network status
window and choose ВЫЙТИ ИЗ СЕТИ. If the host leaves, the room stops
(host migration is not implemented yet).

RELAY: online rooms use the public HiveMQ MQTT broker over TLS
(`broker.hivemq.com:8883`). It is free and requires no registration.
Public brokers have no SLA and may be blocked on some networks. For a
private deployment you can later point the same client at Firebase,
Supabase or your own MQTT broker; the encryption and protocol stay the
same.

PRIVACY: names and moves are encrypted end-to-end. The relay and the
network operator can still see connection metadata: IP addresses,
timing, approximate message sizes and that a room exists. No account
data is ever sent. A compromised client or a weak room code is outside
the encryption model; use a private code and accept only known players.


THREE / FOUR / FIVE-PLAYER FREE-FOR-ALL
---------------------------------------
- 19 boards: see the list above. The map picker groups them by player
  count and sizes from 8x8 up to 24x24.
- Armies have per-map back ranks and pawn directions. Pawns promote on
  the map's promotion line; Twin Queens adds extra queens and pits;
  Fortress puts the fifth army in the centre with promotion upward.
- Turn order follows the seat order: Red → Blue → Yellow → Green
  (→ Purple for 5P). 3P uses Red → Blue → Yellow.
- Checkmate or stalemate eliminates that army. Its pieces stay on the
  board as gray, immobile objects that can still be captured.
- Points: pawn 1, knight 3, bishop 5, rook 5, queen 9; checkmate or
  stalemate 20 to the player who delivered it. A promoted piece is
  worth 1 when captured.
- Last army standing wins; the side panel shows live points and who
  has been eliminated.
- Settings in the 4P window: map, auto-queen, points, castling,
  double pawn move and en passant. Online, only the host can change
  them; guests receive the host's settings with the state.
- Teams, clocks, bots, the 6/8/10/12-player formats and some special
  boards (Breach wall, Nexus) are NOT in 1.7.0. The 3/4/5-player maps
  listed above are implemented.

The map/rule set is an independent implementation inspired by public
4-player chess rules. It does not copy 4playerchess.plus assets or
code. Check that site's terms before reusing its maps.


ANIMATIONS AND SOUND
--------------------
Settings → Игра:
  Звуки               on/off, then Пак: Chess.com / Duolingo /
                      Chess in the Park / Синтез
  Анимации            on/off, then Пак: Chess.com / Duolingo /
                      Chess in the Park
  Масштаб интерфейса  60-100%

The animations are local canvas effects, not Chess.com files. The
Duolingo and Park WAV sets are generated on first run into
`sounds/duolingo/` and `sounds/park/`; the original synthesized set
stays in `sounds/`. No third-party Duolingo/Discord audio is used.
If the Chess.com pack is selected and missing, the app downloads its
default WAV set from a public community mirror into `sounds/chesscom/`
in the user data directory. Those files are NOT included in the
repository or release. If the download fails, the synthesized sounds
remain. Rights in the Chess.com sounds belong to Chess.com; check their
terms. Playback uses paplay/pw-play/aplay/ffplay on Linux, winsound on
Windows and afplay on macOS.


LINUX — .deb (Debian / Ubuntu / derivatives, amd64)
--------------------------------------------------
Install:
  sudo apt install ./chess-upgrader_1.7.0_amd64.deb

Run from the menu "Chess: Upgrader Edition" or:
  chess-upgrader

Depends are standard desktop libraries (X11, Xft, fontconfig, Xss,
Xrender, Xext, zlib). No Python or Pillow dependency; network
libraries are bundled.

Uninstall:
  sudo apt remove chess-upgrader


LINUX — AppImage (x86_64)
-------------------------
  chmod +x Chess-Upgrader-1.7.0-x86_64.AppImage
  ./Chess-Upgrader-1.7.0-x86_64.AppImage

If FUSE 2 is missing:
  ./Chess-Upgrader-1.7.0-x86_64.AppImage --appimage-extract-and-run


LINUX — raw executable (x86_64)
-------------------------------
  chmod +x chess-upgrader-1.7.0-linux-x86_64
  ./chess-upgrader-1.7.0-linux-x86_64

No FUSE. Needs the usual X11/font libraries of a Tk application.


WINDOWS 10/11 (x64)
-------------------
Double-click:
  ChessUpgrader-1.7.0-win64.exe

No installer. SmartScreen may warn because the file is unsigned:
  More info → Run anyway.
If the downloaded file is blocked:
  right-click → Properties → Unblock → OK.

All runtime dependencies are inside the .exe. First launch takes a few
seconds. No administrator rights are required.


USER DATA / SKINS / NETWORK IDENTITY
------------------------------------
Linux:   $XDG_DATA_HOME/chess_upgrader
         (usually ~/.local/share/chess_upgrader)
Windows: %APPDATA%\chess_upgrader

Contents:
  skins/          Chess.com Neo and custom skins
  sounds/         generated WAV sound effects
  state.json      active skin, UI scale, sound/animation and 4P settings
  identity.json   local Ed25519 key (private; no account)
  profile.json    local display name

The bundled Chess.com Neo skin is copied there on first start. No
internet is required for local play. The identity file is local only;
copying it to another machine copies the same network identity, so
normally leave it alone.

Window: minimum 1174x768, resizable, F11 fullscreen, Esc closes
overlays. Settings → Масштаб интерфейса 60–100%. 4P window scales its
board for the 14x14 and 16x16 maps.


CHECKS
------
Engine tests include perft (start depth 4 = 197281, Kiwipete depth 3 =
97862), standard rules, upgrader, same-kind rejection, capture
cooldowns, and four-player movement/promotion/castling/en passant/
check/elimination/state round-trip.

Standalone smoke tests: app start, Tk/Pillow, sound generation,
bundled skin deployment and clean exit. The .deb is verified by
extracting its data archive and running the packaged binary; the
AppImage is tested with --appimage-extract-and-run; the Windows .exe is
built and tested under Wine. Two separate client processes were also
tested against the public relay: create, join, host approval, start,
move, receive the opponent's state and reply. FUSE and physical
Windows/Debian installs are not available on the build host.

See CHANGELOG.txt and SHA256SUMS.txt.


SOURCE / REBUILD
----------------
The source runs on Python 3.10+ with Tkinter and:
  pip install -r requirements.txt   # Pillow, paho-mqtt, cryptography
  python chess_chesscom_design.py

See README_INSTALL.txt for per-OS source instructions. Build assets
and build_linux.sh / build_windows.ps1 are in the project's packaging/
directory. PyInstaller bundles Python, Tk, Pillow, paho-mqtt,
cryptography and the skin.

macOS .app is not included: PyInstaller cannot cross-compile a macOS
bundle from Linux. It must be built on macOS with the same command.
