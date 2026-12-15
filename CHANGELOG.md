CHESS: UPGRADER EDITION — CHANGELOG
===================================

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
