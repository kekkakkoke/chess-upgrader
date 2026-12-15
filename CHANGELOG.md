CHESS: UPGRADER EDITION — CHANGELOG
===================================

1.7.0 — 2026-12-15
------------------
- New fun setting **Time Stop** (off by default, 2-player games):
  after four normal moves the king can stop time and play two moves in
  a row. Every two further moves without using it adds one extra
  consecutive move (4 -> 2, 6 -> 3, 8 -> 4, ...). Works with moves,
  captures, failed captures and upgrader actions; the charge resets
  when used. Online, the host controls the setting and the state is
  synchronized after activation and every extra move.
- New encrypted **room chat** in the network lobby and in the in-game
  chat window (network status -> ЧАТ). Chess.com-style quick phrases
  (GG, Good game, Good luck, Nice move, Well played, Thanks, Oops,
  Rematch?) and emoji. Messages use the same E2E encryption and Ed25519
  signatures as moves and are limited to 300 characters.
- New flat app icon: a gold queen on a chessboard, replacing the
  knight-with-upgrader logo; updated PNG, ICO, .deb, AppImage and
  Windows exe icons.
- Settings card is slightly taller for the Time Stop toggle.
- Includes all 1.6.1 drag/animation fixes and 1.6.0 network/skins/maps.

1.6.1 — 2026-12-15
------------------
- Drag-and-drop now lifts and drops the piece like the original apps:
  the held piece grows, gets a soft shadow and follows the pointer.
  The lift follows the animation pack: Chess.com 1.10x/120 ms,
  Duolingo 1.18x/210 ms springy overshoot, Chess in the Park
  1.24x/160 ms. A legal drop animates from the release point to the
  target and the shadow follows; an invalid drop animates back to the
  origin and settles, keeping the selection.
- 3-5P: the source square is hidden during the slide, fixing a
  duplicate piece left behind. Drop shadows work there too.
- Move/capture timings remain 150 ms cubic (Chess.com), 230 ms
  overshoot (Duolingo) and 200 ms quad (Park); the captured piece
  stays visible until the moving piece lands.
- Includes all 1.6.0 network, room-code, 4P input and skin/map work.

1.6.0 — 2026-12-15
------------------
- Network handshake fixes: both sides re-send `hello` every ~2.2 s
  until the game starts, so a hello or lobby/start message lost to
  broker latency is retried. Accepting a guest now reliably delivers
  the lobby, and the host re-sends the latest start/state on a
  reconnect. Duplicate start messages are ignored.
- Room codes: explicit Ctrl+C / Ctrl+V in the name and code fields,
  Ctrl+C anywhere in the window copies the code, pasted codes are
  normalized and dashes restored. The COPY button now claims the
  X11 clipboard immediately. Manual typing still works.
- Drag-and-drop: press and hold a piece, drag to a square, release;
  works in 2P and 3–5P, including online games on your turn.
  Click-click remains; invalid drops keep selection.
- Animation packs follow the originals more closely: Chess.com
  smooth 150 ms cubic, Duolingo 230 ms overshoot, Park 200 ms quad.
  The invented vertical hop was removed; a captured piece now stays
  visible until the moving piece lands. Switching the sound pack
  plays its move sample.
- Fixed 4P board clicks blocked by the 4P window's own overlay.
- Fixed 4P move animations being erased by an immediate board refresh;
  the captured piece stays visible until the moving piece lands.
- Includes 1.5.0 skin work: six Chess in the Park piece sets and
  Duolingo art, per-skin board palettes, 19 maps for 3/4/5 players,
  3–5 online seats and smaller piece icons.

1.5.1 (internal) — 2026-12-15
----------------------------
(These fixes ship in 1.6.0.)
- Drag-and-drop: press and hold a piece, drag it to a square, release
  to move. Works in 2P and 3–5P, including online games on your turn.
  Click-click remains available. Invalid drops keep the selection.
- Animation packs: Chess.com 150 ms cubic, Duolingo 230 ms overshoot,
  Chess in the Park 200 ms quad; no invented hop.
- Changing the sound pack plays its move sample so the difference is
  audible immediately.
- Fixed 4P input being blocked by its own overlay (window clicks now
  reach the board).
- All 1.5.0 features (authentic Park/Duolingo skins, board palettes,
  19 maps, 3–5 players) are included. Bugfix release.

1.5.0 — 2026-12-15
------------------
- Authentic skin art instead of recoloured Chess.com silhouettes.
  The release bundle now includes the six piece sets from the public
  Discord "Chess in the Park" activity: Default (park), Fantasy,
  Phoenix Star, Pirate, Sci-Fi and Wafer, plus a Duolingo-style
  light/dark set.
- Skins now define their own board palette. Park uses green, Duolingo
  uses light grey/white, Fantasy lavender, Phoenix dark violet,
  Pirate sand/teal, Sci-Fi dark blue, Wafer pink; Classic uses beige.
  The skins rail, editor preview and 3–5P board use the palette.
- Bundled skin assets live in `park_skins/` next to the app (or in
  the PyInstaller bundle). They are third-party art, not MIT; see
  NOTICE. Generated fallback recolours are no longer shown.
- All 1.4.0 features (19 maps, 3–5 players, smaller icons) are
  included.

1.4.0 — 2026-12-15
------------------
- 19 battle maps instead of 2. 4P: Classic Cross, Grand Cross,
  Compact Cross, Mini Cross, Open Court, United Front, Deep Front,
  Broad Front, Center Court, Four Corners, Corner Kings, Twin Queens,
  Octagon Cross and Hexagon Cross. 3P: Classic Cross 3P and Compact
  Cross 3P. 5P: Fortress, Stronghold and Citadel.
- New map picker grouped by 3 / 4 / 5 players, replacing the old
  two-map cycle button. The top-bar tab is now "3–5 ИГРОКОВ".
- The 4-player engine is seat-based: arbitrary board masks, per-army
  back ranks and pawn directions, per-map promotion lines (including
  Fortress centre promotion), castling lines, extra queens, pits and
  five armies. 3P rooms use three arms with an open fourth wing.
- Online rooms support 3, 4 or 5 seats based on the selected map;
  guests receive the seat count and colour order from the host.
- 5-player side panel uses compact rows so all five armies fit at
  768 px; the board scales to rectangular maps and the window resizes
  relayout the table.
- Piece art is smaller: 68 px on the 80 px 2P cell (was 82 px) and
  0.72 of a cell in 3–5P (was 0.78), so icons no longer touch the
  square edges.

1.3.0 — 2026-12-15
------------------
- Skin packs: built-in Duolingo (white + green) and Chess in the Park
  (cream + warm brown) colour treatments. They appear in the skins rail
  and the skin editor as read-only built-ins; pick one like any skin.
  These are original in-game recolours, not official Duolingo/Discord
  assets.
- Online games now show each player's own skin. In 2P the board and
  avatars use your skin for your side and the opponent's skin for their
  side. In 4P the roster shows a king preview and the skin name for
  every online player. Changing your skin during a room publishes it to
  the others; 4P slides use the moving player's skin.
- Settings now choose the sound pack (Chess.com / Duolingo / Chess in
  the Park / synthesized) and the animation pack (Chess.com cubic,
  Duolingo overshoot, Park quick). Packs are persisted in state.json.
- Duolingo and Park sound packs are generated locally as WAV files on
  first run; no extra download and no third-party audio. The Chess.com
  WAV pack is still downloaded at runtime only when selected and
  missing, and is never bundled.
- Capture sparkle colour follows the animation pack.
- Settings card is 20px taller so the footer buttons (СБРОСИТЬ /
  ГОТОВО) are no longer clipped.
- 4P and 2P move animations use the correct per-side skin (previously
  the moving piece could flash in the local player's skin).

1.2.0 — 2026-12-15
------------------
- Visual refresh toward Chess.com: full-width top bar with the brand,
  Play / 4 Players / Online tabs and Settings; lighter Chess.com-brown
  background; cleaner spacing; gold upgrader accent instead of neon
  yellow; simpler sidebar without duplicate header and tip card.
- The 4-player screen is now an in-window overlay, matching the skin
  editor; its board/sidebar are centred and capped for large windows.
- Chess.com default WAV sound pack downloaded on first run; synthesized
  fallback retained.
- Delete saved custom skins from the editor (1.1.1 feature).
- Low zoom (60%) layout keeps a readable 240px sidebar and 560px main
  minimum instead of clipping.

1.1.2 — 2026-12-15
------------------
- The 4-player game now opens inside the main window as an overlay, like
  the skin editor, instead of a separate Toplevel window. Esc closes it;
  resizing the main window keeps the 4P screen on top.
- Chess.com-style sounds: on first run the app downloads the Chess.com
  default WAV set into the user's data directory and uses it for move,
  capture, castle, check, promotion, game end and illegal moves. The
  files are NOT bundled in the repository or release; if the download is
  unavailable, the original synthesized sounds remain as fallback.
  Rights in the Chess.com sounds belong to Chess.com; see NOTICE.

1.1.1 — 2026-12-15
------------------
- The skin editor can now delete a saved custom skin directly, with an
  in-editor confirmation. Built-in Classic and downloaded Chess.com Neo
  are protected. Deleting the active skin falls back to Chess.com Neo
  (or Classic) and updates state; the editor closes and the skins rail
  refreshes. Unsaved changes are explicitly mentioned in the warning.

1.1.0 — 2026-12-15
------------------
- Online rooms by invitation code for 2 players and 4-player
  free-for-all, Windows <-> Linux.
- E2E encryption (AES-GCM) + Ed25519 signatures over a public MQTT
  relay; hashed room topic; no account or personal data. Host approval
  for join requests. Room status window with leave button.
- Four-player free-for-all engine: Classic Cross 14x14 and Grand Cross
  16x16, four armies, clockwise turns, pawns promoting on their eighth
  rank, double pawn, en passant, castling, check/mate/stalemate,
  elimination with gray pieces, points, last army standing, state
  serialization and network sync.
- 4P settings: map, auto-queen, points, castling, double pawn, en
  passant; host-authoritative in online rooms.
- Chess.com-style slide animations for moves, castling, promotion and
  captures; on/off setting and animation label (Chess.com now,
  Duolingo/Discord packs planned).
- Synthesized Chess.com-style sounds for move, capture, castle, check,
  promotion, win, lose, draw, illegal and notification; on/off setting;
  no copyrighted audio bundled.
- Settings persistence for sound, animations and 4P options; version
  shown in the title and sidebar.
- Network tests: two separate app processes created a room, approved a
  guest, started, moved and synchronized both moves through the public
  relay. Four-player engine/state and four-client lobby/state paths
  are covered by tests.

Known limitations in 1.1.0:
  - Only free-for-all; teams and clocks are not implemented.
  - Two cross boards; the other 4playerchess.plus board shapes and
    3/5/6+ player formats are not implemented.
  - No random matchmaking or public lobby; invite code only.
  - No host migration: if the host leaves, the room stops.
  - Public MQTT relay has no SLA and exposes connection metadata.
  - Chess.com/ Duolingo / Discord animation packs: only a Chess.com
    style is included; the other packs are placeholders for later.

1.0.1 — 2026-12-13
------------------
- Captures (including failed captures) count toward the upgrader
  cooldown; a capture toast and a both-sides cooldown line make it
  visible after the turn passes.
- Same-kind upgrades are rejected by the engine and dimmed/marked
  "ТА ЖЕ" in the upgrader.
- Larger initial window, minimum font size, scaled settings and
  upgrader overlays; zoom +/- debounced so it no longer freezes.
- Version shown in the title/sidebar.

1.0.0 — 2026-12-10
------------------
- First standalone release: .deb, AppImage, raw Linux and Windows .exe
  with Python/Tk/Pillow/Chess.com Neo bundled.
- Dark UI, skins rail, skin editor, ZIP/URL/folder import, manual
  promotion, resize/fullscreen/zoom, settings, deposit-dependent
  upgrade chance, failed-capture explosion/toast.
