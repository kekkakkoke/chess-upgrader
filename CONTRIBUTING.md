# Contributing

Thanks for taking a look.

## Before opening an issue

- Search existing issues.
- Include the version, OS, Python/Tk versions, and whether the problem is
  local, 4P or online.
- For online issues, never paste a room code that is still in use,
  `identity.json`, `profile.json` or another player's data.
- Security problems: use the private advisory flow in
  [SECURITY.md](SECURITY.md), not a public issue.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python chess_upgrader.py
```

Run the engine tests before a PR:

```bash
python test_engine.py
```

The tests do not open a window. They cover perft, normal chess rules,
the upgrader, the 4P engine, and state serialization.

## What not to commit

- Build outputs (`build/`, `dist/`, `*.spec`, `.deb`, `.AppImage`,
  `.exe`, raw onefile binaries).
- Local data (`state.json`, `identity.json`, `profile.json`, `skins/`,
  `sounds/`).
- The Chess.com Neo PNGs or `chesscom_neo_skin.zip` — these are
  third-party assets, not part of the MIT source. See [NOTICE](NOTICE).
- Backups, `__pycache__`, virtualenvs, raw test screenshots.

## Style

- The application is deliberately a single `chess_upgrader.py` file;
  keep the hard-coded dark theme, no ttk/system theme dependence.
- Match the existing naming and comment density.
- Add a test to `test_engine.py` for engine changes.
- Keep online protocol changes backward-compatible or bump the
  protocol version and document it in `docs/ONLINE.md`.
- Do not replace the generated sounds with copyrighted Chess.com audio.
