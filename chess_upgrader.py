#!/usr/bin/env python3
"""
Chess: Upgrader Edition
=======================

A self-contained Tkinter chess game with a skin-upgrader inspired by
upgrader.life: pick a piece to risk, pick the piece you want, spin the
chance wheel.

The UI theme is hard-coded (no ttk, no system theme colours). Piece skins
are PNG sets stored in the user's data directory; the built-in Classic
skin is drawn from solid font glyphs, while a Chess.com Neo set can be
downloaded and user skins can be drawn in the built-in editor.
"""

import base64
import hashlib
import hmac
import io
import json
import math
import os
import queue
import random
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
import zipfile
import urllib.error
import urllib.parse
import urllib.request
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk
    HAS_PIL = True
except Exception:  # Pillow is only needed for image skins and the editor
    Image = ImageDraw = ImageFilter = ImageFont = ImageTk = None
    HAS_PIL = False

try:
    import paho.mqtt.client as mqtt
    HAS_MQTT = True
except Exception:
    mqtt = None
    HAS_MQTT = False

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAS_CRYPTO = True
except Exception:
    hashes = serialization = ed25519 = AESGCM = None
    HAS_CRYPTO = False

# ============================================================
# CONSTANTS & THEME
# ============================================================

APP_TITLE = "Chess: Upgrader Edition"
APP_VERSION = "1.7.0"
BOARD_SIZE = 640
CELL = BOARD_SIZE // 8
WINDOW_W = 1174
WINDOW_H = 768
SIDE_W = 300
SKIN_RAIL_W = 170

# Design metrics used by the resizable main screen. Everything is rebuilt
# at a uniform scale, so the whole game fits any window or fullscreen size.
BASE_MAIN_W = WINDOW_W - 32
BASE_MAIN_H = WINDOW_H - 32
BASE_RAIL_W = 170
BASE_SIDE_W = 300
BASE_BOARD = 640
BASE_GAP = 16
BASE_BAR = 40
BASE_BAR_GAP = 8
MIN_UI_ZOOM = 60
MAX_UI_ZOOM = 100
PIECE_IMAGE_SIZE = 256

# Chess.com-inspired dark palette
ROOT_BG = "#312e2b"
TOPBAR_BG = "#1e1c1a"
PANEL = "#272522"
PANEL_2 = "#2f2c29"
PANEL_DARK = "#1c1b19"
CARD_BG = "#2b2926"
BORDER = "#403d39"
TEXT = "#f5f4f2"
MUTED = "#a6a29b"
DIM = "#77736c"
GREEN = "#81b64c"
GREEN_HOVER = "#9acb5f"
GREEN_DARK = "#5f8b36"
GREEN_TEXT = "#16240d"
YELLOW = "#f0b232"
YELLOW_HOVER = "#ffc857"
YELLOW_DARK = "#b8861f"
ORANGE = "#e8933a"
RED = "#d9534f"
RED_DARK = "#9c2f2b"
LIGHT_SQUARE = "#eeeed2"
DARK_SQUARE = "#769656"
SELECTED = "#f6f669"
LAST_MOVE = "#cdd26a"
CHECK_RED = "#e05248"

# Upgrader overlay (black / yellow, like the site)
UP_BG = "#0b0b0b"
UP_CARD = "#141414"
UP_CARD_2 = "#1b1b1b"
UP_BORDER = "#2a2a2a"
UP_TEXT = "#f7f6f2"
UP_MUTED = "#8e8a83"
UP_DIM = "#5f5b55"
UP_RED = "#ff5b4d"

# Both colours use the dense (filled) glyph shapes. draw_piece() applies the
# side colour, so white pieces are solid silhouettes instead of hollow
# outline glyphs.
GLYPHS = {
    "K": "♚", "Q": "♛", "R": "♜", "B": "♝", "N": "♞", "P": "♟",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}

PIECE_NAMES = {
    "P": "Пешка", "N": "Конь", "B": "Слон",
    "R": "Ладья", "Q": "Ферзь", "K": "Король",
}

PROMOTION_TOAST = {
    "Q": "Пешка стала ферзём",
    "R": "Пешка стала ладьёй",
    "B": "Пешка стала слоном",
    "N": "Пешка стала конём",
}

# Quick chat, in the spirit of the Chess.com lobby phrases.
CHAT_PRESETS = (
    "GG", "Good game", "Good luck", "Nice move",
    "Well played", "Thanks", "Oops", "Rematch?",
)
CHAT_EMOJI = ("👍", "😂", "🔥", "👏", "🤝", "😮", "🎉", "♟️")

VALUE = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}

DEFAULT_CHANCES = {"P": 45, "N": 35, "B": 35, "R": 25, "Q": 15}
DEFAULT_FAILED_CAPTURE = 30
DEFAULT_COOLDOWN = 3
CHANCE_KEYS = ("P", "N", "B", "R", "Q")


def upgrade_chance_percent(deposit_piece, target_kind, chances):
    """Base chance of the target, reduced when the stake is cheaper.

    Equal (or more valuable) stake keeps the full base chance; a pawn
    staked for a queen gets 0.5 + 0.5 * (1/9) of the base.
    """
    base = max(0, min(100, int(chances.get(target_kind, 0))))
    if deposit_piece in (None, "."):
        return base
    deposit_value = max(1, VALUE.get(deposit_piece.upper(), 1))
    target_value = max(1, VALUE.get(target_kind, 1))
    factor = 0.5 + 0.5 * min(1.0, deposit_value / target_value)
    return max(0, min(100, int(round(base * factor))))

# ------------------------------------------------------------
# SKINS
# ------------------------------------------------------------

PIECE_CODES = (
    "wP", "wN", "wB", "wR", "wQ", "wK",
    "bP", "bN", "bB", "bR", "bQ", "bK",
)
PIECE_LABELS = {
    "wP": "Белая пешка", "wN": "Белый конь", "wB": "Белый слон",
    "wR": "Белая ладья", "wQ": "Белый ферзь", "wK": "Белый король",
    "bP": "Чёрная пешка", "bN": "Чёрный конь", "bB": "Чёрный слон",
    "bR": "Чёрная ладья", "bQ": "Чёрный ферзь", "bK": "Чёрный король",
}
SKIN_PREVIEW_CODES = ("wP", "wN", "bQ", "bK")
CLASSIC_SKIN_ID = "classic"
CHESSCOM_SKIN_ID = "chesscom_neo"
CHESSCOM_SKIN_NAME = "Chess.com Neo"
CHESSCOM_BASE = "https://images.chesscomfiles.com/chess-themes/pieces/neo/150/"
CHESSCOM_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.chess.com/",
    "Accept": "image/png,image/*;q=0.8,*/*;q=0.5",
}
GENERIC_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/zip,application/octet-stream,*/*",
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_ZIP_BYTES = 30 * 1024 * 1024
SKIN_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


class SkinImportError(Exception):
    pass


def user_data_dir():
    custom = os.environ.get("CHESS_UPGRADER_DATA")
    if custom:
        return Path(custom).expanduser()
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA") or Path.home())
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return base / "chess_upgrader"


DATA_DIR = user_data_dir()
SKINS_DIR = DATA_DIR / "skins"
STATE_FILE = DATA_DIR / "state.json"


def resource_path(*parts):
    """Path to a bundled resource (PyInstaller onefile or the script dir)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def ensure_bundled_chesscom_skin():
    """Copy the Chess.com skin shipped with the app into user data once."""
    if not HAS_PIL:
        return
    source = resource_path("chesscom_neo")
    if not source.is_dir():
        return
    target = SKINS_DIR / CHESSCOM_SKIN_ID
    if target.is_dir():
        return
    tmp = SKINS_DIR / ".chesscom_neo.tmp"
    try:
        ensure_data_dirs()
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(source, tmp)
        if target.exists():
            shutil.rmtree(target)
        os.replace(tmp, target)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)


def ensure_data_dirs():
    try:
        SKINS_DIR.mkdir(parents=True, exist_ok=True)
        return True
    except OSError:
        return False


def read_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(data):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
        return True
    except OSError:
        return False


def piece_code(piece):
    return ("w" if piece.isupper() else "b") + piece.upper()


def fit_piece_image(image, size=PIECE_IMAGE_SIZE):
    """Convert any image to a transparent square RGBA canvas."""
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    # Force a complete read and detach from the (possibly closed) file handle.
    image = Image.frombytes("RGBA", image.size, image.tobytes())
    if image.size != (size, size):
        image = image.resize((size, size), Image.LANCZOS)
    return image


def load_piece_bytes(data, size=PIECE_IMAGE_SIZE):
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    try:
        with Image.open(io.BytesIO(data)) as image:
            return fit_piece_image(image, size)
    except Exception as exc:
        raise SkinImportError(f"Не удалось прочитать изображение: {exc}") from exc


def dim_rgba(image):
    if not HAS_PIL:
        return image
    red, green, blue, alpha = image.split()
    factor = 0.52
    red = red.point(lambda value: int(value * factor))
    green = green.point(lambda value: int(value * factor))
    blue = blue.point(lambda value: int(value * factor))
    return Image.merge("RGBA", (red, green, blue, alpha))


def download_bytes(url, headers, limit=MAX_IMAGE_BYTES, timeout=20):
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(limit + 1)
    except Exception as exc:
        raise SkinImportError(f"Не удалось скачать {url}: {exc}") from exc
    if len(data) > limit:
        raise SkinImportError("Файл слишком большой")
    return data


class Skin:
    """A piece set. `images` is None for the built-in glyph skin."""

    def __init__(self, skin_id, name, source, images=None, path=None,
                 builtin=False, board=None):
        self.id = skin_id
        self.name = name
        self.source = source
        self.images = images
        self.path = path
        self.builtin = builtin
        self.board = board if board and len(board) == 2 else (
            LIGHT_SQUARE, DARK_SQUARE
        )
        self._tk_cache = {}

    @property
    def is_image(self):
        return bool(self.images)

    @property
    def board_piece_size(self):
        return 68 if self.images else 62

    def copy_images(self):
        if not self.images:
            return None
        return {code: image.copy() for code, image in self.images.items()}

    def tk_image(self, code, size, dim=False):
        if not self.images or code not in self.images:
            return None
        key = (code, size, dim)
        cached = self._tk_cache.get(key)
        if cached is not None:
            return cached
        image = self.images[code]
        if dim:
            image = dim_rgba(image)
        image = image.resize((size, size), Image.LANCZOS)
        photo = ImageTk.PhotoImage(image)
        self._tk_cache[key] = photo
        return photo

    def draw(self, canvas, x, y, piece, size, tags=(), dim=False):
        if self.images:
            photo = self.tk_image(piece_code(piece), size, dim)
            if photo is not None:
                canvas.create_image(x, y, image=photo, tags=tags)
                return
        draw_piece(canvas, x, y, piece, size, tags=tags, dim=dim)

    def tk_image_tinted(self, code, size, color, dim=False):
        """A white piece image recoloured for four-player armies."""
        if not self.images or code not in self.images or not HAS_PIL:
            return None
        key = ("tint", code, size, color, dim)
        cached = self._tk_cache.get(key)
        if cached is not None:
            return cached
        image = self.images[code]
        if dim:
            image = dim_rgba(image)
        image = image.convert("RGBA")
        rgb = color.lstrip("#")
        solid = Image.new("RGBA", image.size,
                          (int(rgb[0:2], 16), int(rgb[2:4], 16),
                           int(rgb[4:6], 16), 255))
        solid.putalpha(image.getchannel("A"))
        solid = solid.resize((size, size), Image.LANCZOS)
        photo = ImageTk.PhotoImage(solid)
        self._tk_cache[key] = photo
        return photo

    def draw_colored(self, canvas, x, y, kind, size, color, tags=(),
                     dim=False):
        """Draw a piece in an arbitrary army colour (four-player mode)."""
        if self.images:
            photo = self.tk_image_tinted("w" + kind.upper(), size, color, dim)
            if photo is not None:
                canvas.create_image(x, y, image=photo, tags=tags)
                return
        glyph = GLYPHS[kind.upper()]
        fill = color
        if dim:
            fill = blend(fill, "#151412", 0.62)
        outline = "#14130f" if not dim else "#37342e"
        font = piece_font(size)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            canvas.create_text(x + dx, y + dy, text=glyph, font=font,
                               fill=outline, tags=tags)
        canvas.create_text(x, y, text=glyph, font=font, fill=fill, tags=tags)

    def clear_cache(self):
        self._tk_cache = {}


def classic_skin():
    return Skin(
        CLASSIC_SKIN_ID, "Классика", "встроенный",
        images=None, path=None, builtin=True,
        board=("#f0d9b5", "#b58863"),
    )


_THEME_SKIN_CACHE = {}


def _piece_font_path():
    for path in (
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/seguisym.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Apple Symbols.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
    ):
        if Path(path).is_file():
            return path
    return None


def _tint_image(image, colour, outline):
    image = image.convert("RGBA")
    alpha = image.getchannel("A")
    solid = Image.new("RGBA", image.size, colour)
    solid.putalpha(alpha)
    if not outline:
        return solid
    grown = alpha.filter(ImageFilter.MaxFilter(5))
    edge = Image.new("RGBA", image.size, outline)
    edge.putalpha(grown)
    edge.alpha_composite(solid)
    return edge


def theme_skin(skin_id, name, light, dark, outline):
    """A built-in recoloured set derived from the active Chess.com art.

    These are original colour treatments for use in this game; they are
    not official Duolingo or Discord assets.
    """
    if not HAS_PIL:
        return None
    key = (skin_id, light, dark, outline)
    cached = _THEME_SKIN_CACHE.get(key)
    if cached is not None:
        return cached
    base = None
    try:
        base = _read_skin_dir(SKINS_DIR / CHESSCOM_SKIN_ID)
    except Exception:
        base = None
    images = {}
    if base is not None and base.images:
        for code in PIECE_CODES:
            image = base.images[code]
            colour = light if code[0] == "w" else dark
            images[code] = _tint_image(image, colour, outline)
    else:
        font_path = _piece_font_path()
        try:
            font = ImageFont.truetype(font_path, 196) if font_path else \
                ImageFont.load_default()
        except Exception:
            font = ImageFont.load_default()
        for code in PIECE_CODES:
            image = Image.new("RGBA", (PIECE_IMAGE_SIZE, PIECE_IMAGE_SIZE),
                              (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            colour = light if code[0] == "w" else dark
            draw.text((PIECE_IMAGE_SIZE // 2, PIECE_IMAGE_SIZE // 2),
                      GLYPHS[code[1]], font=font, fill=colour, anchor="mm",
                      stroke_width=4, stroke_fill=outline)
            images[code] = image
    skin = Skin(skin_id, name, "встроенный", images=images,
                path=None, builtin=True)
    _THEME_SKIN_CACHE[key] = skin
    return skin


def _read_skin_dir(path):
    if not HAS_PIL:
        return None
    manifest = {}
    manifest_path = path / "skin.json"
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
        except (OSError, ValueError):
            manifest = {}
    pieces = manifest.get("pieces") if isinstance(manifest, dict) else None
    images = {}
    for code in PIECE_CODES:
        filename = None
        if isinstance(pieces, dict):
            candidate = pieces.get(code)
            if candidate:
                filename = path / candidate
        if filename is None or not filename.exists():
            filename = path / f"{code}.png"
        if not filename.exists():
            continue
        try:
            with Image.open(filename) as image:
                images[code] = fit_piece_image(image)
        except Exception:
            continue
    if len(images) != len(PIECE_CODES):
        return None
    name = ""
    source = "импорт"
    board = None
    if isinstance(manifest, dict):
        name = str(manifest.get("name") or "")
        source = str(manifest.get("source") or source)
        raw_board = manifest.get("board")
        if (isinstance(raw_board, (list, tuple)) and len(raw_board) == 2
                and all(isinstance(colour, str) and colour.startswith("#")
                        and len(colour) in (4, 7) for colour in raw_board)):
            board = tuple(raw_board)
    if not name:
        name = path.name
    skin_id = path.name
    return Skin(skin_id, name, source, images=images, path=path,
                builtin=(skin_id == CHESSCOM_SKIN_ID), board=board)


def _save_skin_dir(path, name, images, source, extra=None):
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".skin-", dir=path.parent))
    try:
        for code, image in images.items():
            image.save(tmp / f"{code}.png", "PNG")
        manifest = {
            "format": 1,
            "name": name,
            "source": source,
            "pieces": {code: f"{code}.png" for code in PIECE_CODES},
        }
        if extra:
            manifest.update(extra)
        with open(tmp / "skin.json", "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
        if path.exists():
            shutil.rmtree(path)
        os.replace(tmp, path)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def chesscom_import():
    """Download the Chess.com Neo set into the user's skin folder."""
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    if not ensure_data_dirs():
        raise SkinImportError("Не удалось создать папку скинов")
    images = {}
    for code in PIECE_CODES:
        url = CHESSCOM_BASE + code.lower() + ".png"
        data = download_bytes(url, CHESSCOM_HEADERS, MAX_IMAGE_BYTES, 20)
        images[code] = load_piece_bytes(data)
    _save_skin_dir(
        SKINS_DIR / CHESSCOM_SKIN_ID,
        CHESSCOM_SKIN_NAME,
        images,
        "chess.com",
        {"author": "chess.com", "url": "https://www.chess.com/"},
    )
    return CHESSCOM_SKIN_ID


def _tokens_for_piece(path_string):
    path = Path(path_string)
    parts = list(path.parent.parts) + [path.stem]
    tokens = []
    for part in parts:
        tokens.extend(
            token for token in re.split(r"[^a-z0-9]+", part.lower()) if token
        )
    return path.stem.lower(), tokens


def parse_piece_filename(path_string):
    """Best-effort piece code from names like wp.png, white-pawn.png, klt45."""
    stem, tokens = _tokens_for_piece(path_string)
    if len(stem) == 2 and stem[0] in "wb" and stem[1] in "pnbrqk":
        return stem[0] + stem[1].upper()

    # Cburnett / Wikimedia naming: klt45, qdt45, ...
    match = re.search(r"([pnbrqk])(lt|dt)", stem)
    if match:
        kind = match.group(1)
        colour = "w" if match.group(2) == "lt" else "b"
        return colour + kind.upper()

    colour = None
    kind = None
    for token in tokens:
        if token in ("white", "light"):
            colour = "w"
        elif token in ("black", "dark"):
            colour = "b"
        elif token == "w" and colour is None:
            colour = "w"
        elif token == "b" and colour is None:
            colour = "b"
        if kind is None:
            if token in ("pawn", "p"):
                kind = "P"
            elif token in ("knight", "horse", "n"):
                kind = "N"
            elif token in ("bishop", "b"):
                kind = "B"
            elif token in ("rook", "r"):
                kind = "R"
            elif token in ("queen", "q"):
                kind = "Q"
            elif token in ("king", "k"):
                kind = "K"
    if colour and kind:
        return colour + kind
    return None


def _zip_skin_entries(data, display_name):
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise SkinImportError("Это не ZIP-архив") from exc

    files = {}
    manifest = None
    for info in archive.infolist():
        if info.is_dir():
            continue
        name = info.filename
        base = Path(name).name
        if base.startswith(".") or "__MACOSX" in name:
            continue
        suffix = Path(base).suffix.lower()
        if suffix == ".json" and base.lower() == "skin.json":
            try:
                manifest = json.loads(archive.read(info).decode("utf-8"))
            except Exception:
                manifest = None
            continue
        if suffix not in SKIN_IMAGE_EXTS:
            continue
        if info.file_size > MAX_IMAGE_BYTES:
            continue
        files[name] = archive.read(info)
    if not files:
        raise SkinImportError("В архиве не найдены изображения фигур")

    mapping = {}
    if isinstance(manifest, dict) and isinstance(manifest.get("pieces"), dict):
        for code, filename in manifest["pieces"].items():
            if code not in PIECE_CODES or not isinstance(filename, str):
                continue
            if filename in files:
                mapping[code] = files[filename]
                continue
            for name, payload in files.items():
                if Path(name).name == Path(filename).name:
                    mapping[code] = payload
                    break
    else:
        for name, payload in files.items():
            code = parse_piece_filename(name)
            if code and code not in mapping:
                mapping[code] = payload
    missing = [code for code in PIECE_CODES if code not in mapping]
    if missing:
        names = ", ".join(PIECE_LABELS[code] for code in missing)
        raise SkinImportError(f"В наборе не хватает: {names}")

    images = {code: load_piece_bytes(mapping[code]) for code in PIECE_CODES}
    name = display_name
    if isinstance(manifest, dict) and manifest.get("name"):
        name = str(manifest["name"])
    return name, images


def import_zip_bytes(data, display_name="Импортированный скин"):
    if len(data) > MAX_ZIP_BYTES:
        raise SkinImportError("ZIP слишком большой")
    name, images = _zip_skin_entries(data, display_name)
    if not ensure_data_dirs():
        raise SkinImportError("Не удалось создать папку скинов")
    skin_id = import_skin_images(name, images, "импорт")
    return skin_id


def import_skin_images(name, images, source="импорт", existing_path=None):
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    if not ensure_data_dirs():
        raise SkinImportError("Не удалось создать папку скинов")
    name = (name or "Импортированный скин").strip()[:60] or "Импортированный скин"
    if existing_path is not None:
        path = Path(existing_path)
        skin_id = path.name
    else:
        skin_id = "user-" + uuid.uuid4().hex[:10]
        path = SKINS_DIR / skin_id
    _save_skin_dir(path, name, images, source)
    return skin_id


def import_zip_file(path):
    with open(path, "rb") as handle:
        data = handle.read(MAX_ZIP_BYTES + 1)
    return import_zip_bytes(data, Path(path).stem)


def import_zip_url(url):
    if not url.lower().startswith(("http://", "https://")):
        raise SkinImportError("Нужна ссылка http:// или https://")
    data = download_bytes(url, GENERIC_HEADERS, MAX_ZIP_BYTES, 30)
    name = Path(urllib.parse.urlparse(url).path).stem or "Импорт из интернета"
    return import_zip_bytes(data, name)


def import_folder(path):
    if not HAS_PIL:
        raise SkinImportError("Для скинов нужен Pillow: pip install pillow")
    root = Path(path)
    if not root.is_dir():
        raise SkinImportError("Папка не найдена")
    files = {}
    manifest = None
    for file_path in root.rglob("*"):
        if not file_path.is_file():
            continue
        relative = file_path.relative_to(root).as_posix()
        if file_path.name.lower() == "skin.json":
            try:
                manifest = json.loads(file_path.read_text(encoding="utf-8"))
            except Exception:
                manifest = None
            continue
        if file_path.suffix.lower() not in SKIN_IMAGE_EXTS:
            continue
        try:
            files[relative] = file_path.read_bytes()
        except OSError:
            continue
    if not files:
        raise SkinImportError("В папке не найдены изображения фигур")
    mapping = {}
    if isinstance(manifest, dict) and isinstance(manifest.get("pieces"), dict):
        for code, filename in manifest["pieces"].items():
            if code not in PIECE_CODES or not isinstance(filename, str):
                continue
            if filename in files:
                mapping[code] = files[filename]
            else:
                for name, payload in files.items():
                    if Path(name).name == Path(filename).name:
                        mapping[code] = payload
                        break
    else:
        for name, payload in files.items():
            code = parse_piece_filename(name)
            if code and code not in mapping:
                mapping[code] = payload
    missing = [code for code in PIECE_CODES if code not in mapping]
    if missing:
        names = ", ".join(PIECE_LABELS[code] for code in missing)
        raise SkinImportError(f"В наборе не хватает: {names}")
    images = {code: load_piece_bytes(mapping[code]) for code in PIECE_CODES}
    skin_name = root.name
    if isinstance(manifest, dict) and manifest.get("name"):
        skin_name = str(manifest["name"])
    return import_skin_images(skin_name, images, "импорт")


class SkinManager:
    def __init__(self):
        self.skins = []
        self.active_id = CLASSIC_SKIN_ID
        self.state_active = None
        self.reload()

    def reload(self):
        ensure_data_dirs()
        loaded = []
        if HAS_PIL and SKINS_DIR.exists():
            for path in sorted(SKINS_DIR.iterdir()):
                if path.is_dir():
                    skin = _read_skin_dir(path)
                    if skin:
                        loaded.append(skin)
        chesscom = next(
            (skin for skin in loaded if skin.id == CHESSCOM_SKIN_ID), None
        )
        themes = []
        park_root = resource_path("park_skins")
        if HAS_PIL and park_root.is_dir():
            for sid in ("duolingo", "park_default", "park_fantasy",
                        "park_phoenix", "park_pirate", "park_scifi",
                        "park_wafer"):
                path = park_root / sid
                if not path.is_dir():
                    continue
                skin = _read_skin_dir(path)
                if skin is not None:
                    skin.builtin = True
                    themes.append(skin)
        bundled_ids = {skin.id for skin in themes}
        users = [skin for skin in loaded
                 if skin.id not in bundled_ids
                 and skin.id != CHESSCOM_SKIN_ID]
        users.sort(key=lambda skin: skin.name.lower())
        self.skins = (([chesscom] if chesscom else []) + themes + users
                      + [classic_skin()])

        state = read_state()
        self.state_active = state.get("active_skin")
        valid = {skin.id for skin in self.skins}
        if self.state_active in valid:
            self.active_id = self.state_active
        elif chesscom is not None:
            self.active_id = CHESSCOM_SKIN_ID
        elif self.active_id in valid:
            self.active_id = self.active_id
        else:
            self.active_id = CLASSIC_SKIN_ID

    def get(self, skin_id):
        return next((skin for skin in self.skins if skin.id == skin_id), None)

    def active(self):
        return self.get(self.active_id) or classic_skin()

    def has_chesscom(self):
        return any(skin.id == CHESSCOM_SKIN_ID for skin in self.skins)

    def set_active(self, skin_id):
        skin = self.get(skin_id)
        if skin is None:
            return None
        self.active_id = skin_id
        state = read_state()
        state["active_skin"] = skin_id
        write_state(state)
        return skin

    def delete_skin(self, skin_id):
        """Delete a user skin folder. Built-in and downloaded sets stay."""
        if skin_id in (CLASSIC_SKIN_ID, CHESSCOM_SKIN_ID):
            return False
        skin = self.get(skin_id)
        if skin is None or skin.builtin or skin.path is None:
            return False
        root = SKINS_DIR.resolve()
        try:
            path = Path(skin.path).resolve()
        except OSError:
            return False
        if path == root or path.parent != root:
            return False
        try:
            if path.is_dir():
                shutil.rmtree(path)
            elif path.is_file():
                path.unlink()
            else:
                return False
        except OSError:
            return False
        was_active = (self.active_id == skin_id
                      or read_state().get("active_skin") == skin_id)
        self.reload()
        if was_active:
            state = read_state()
            state["active_skin"] = self.active_id
            write_state(state)
        return True

KNIGHT_STEPS = (
    (-2, -1), (-2, 1), (-1, -2), (-1, 2),
    (1, -2), (1, 2), (2, -1), (2, 1),
)
RAYS = (
    (-1, 0), (1, 0), (0, -1), (0, 1),
    (-1, -1), (-1, 1), (1, -1), (1, 1),
)

# Fonts are selected once at runtime. Negative sizes are pixels, so the
# layout does not follow the OS font-scaling preferences. A small floor keeps
# captions readable even when the window (and uniform scale) is very small.
UI_FAMILY = "DejaVu Sans"
PIECE_FAMILY = "DejaVu Sans"
UI_FONT_MIN_PX = 9


def init_fonts():
    global UI_FAMILY, PIECE_FAMILY
    families = set(tkfont.families())
    for name in ("Inter", "Segoe UI", "Helvetica Neue", "Noto Sans",
                 "DejaVu Sans", "Liberation Sans"):
        if name in families:
            UI_FAMILY = name
            break
    for name in ("DejaVu Sans", "Noto Sans Symbols", "Noto Sans Symbols 2",
                 "Segoe UI Symbol", "Apple Symbols", "Arial Unicode MS"):
        if name in families:
            PIECE_FAMILY = name
            break


def ui_font(size, bold=False):
    size = max(UI_FONT_MIN_PX, int(round(size)))
    if bold:
        return (UI_FAMILY, -size, "bold")
    return (UI_FAMILY, -size)


def piece_font(size):
    return (PIECE_FAMILY, -size)


CHESSCOM_SOUND_BASE = (
    "https://raw.githubusercontent.com/Orivoir/"
    "scraping-sound-effects-chess.com/main/assets/default/"
)
CHESSCOM_SOUND_FILES = {
    "move": "move-self.wav",
    "capture": "capture.wav",
    "castle": "castle.wav",
    "check": "move-check.wav",
    "promote": "promote.wav",
    "win": "game-end.wav",
    "lose": "game-end.wav",
    "draw": "game-end.wav",
    "illegal": "illegal.wav",
}


class SoundManager:
    """Chess.com-style sounds, with locally synthesized fallbacks."""

    NAMES = ("move", "capture", "castle", "check", "promote", "win",
             "lose", "draw", "illegal", "notify")

    def __init__(self, settings):
        self.settings = settings
        self.dir = DATA_DIR / "sounds"
        self.pack_dir = self.dir / "chesscom"
        self._ready = False
        self._player = None
        self._ensure_files()
        self._ensure_theme_packs()

    # ---------- Chess.com sound pack ----------

    def has_pack(self, pack="chesscom"):
        folder = self.dir / pack if pack in ("chesscom", "duolingo", "park") else self.dir
        for name in CHESSCOM_SOUND_FILES:
            path = folder / (name + ".wav")
            try:
                if not path.is_file() or path.stat().st_size < 1000:
                    return False
            except OSError:
                return False
        return True

    def download_pack(self):
        """Download the Chess.com default WAVs into the user's data folder.

        The files are not redistributed in the repository or release; this
        is a first-run convenience with a synthesized fallback.
        """
        try:
            self.pack_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        cache = {}
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "audio/wav,audio/*;q=0.9,*/*;q=0.5",
        }
        for name, source in CHESSCOM_SOUND_FILES.items():
            target = self.pack_dir / (name + ".wav")
            try:
                if target.is_file() and target.stat().st_size > 1000:
                    continue
            except OSError:
                pass
            data = cache.get(source)
            if data is None:
                url = CHESSCOM_SOUND_BASE + source
                try:
                    request = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(request, timeout=20) as response:
                        data = response.read(2 * 1024 * 1024 + 1)
                except Exception:
                    return False
                if not data or len(data) > 2 * 1024 * 1024 or data[:4] != b"RIFF":
                    return False
                cache[source] = data
            tmp = target.with_suffix(".tmp")
            try:
                tmp.write_bytes(data)
                os.replace(tmp, target)
            except OSError:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                return False
        return self.has_pack()

    # ---------- synthesis ----------

    @staticmethod
    def _tone(freq, duration, amp=0.35, decay=8.0, noise=0.0,
              slide=1.0, rate=44100):
        count = max(1, int(rate * duration))
        out = []
        phase = 0.0
        for i in range(count):
            t = i / rate
            progress = i / max(1, count - 1)
            f = freq * (1.0 + (slide - 1.0) * progress)
            phase += math.tau * f / rate
            envelope = math.exp(-decay * t)
            # short fade-in/out to avoid clicks
            fade = min(1.0, i / max(1, int(rate * 0.004)),
                       (count - i) / max(1, int(rate * 0.006)))
            value = math.sin(phase) * (1.0 - noise)
            if noise:
                value += (random.random() * 2.0 - 1.0) * noise
            out.append(value * amp * envelope * fade)
        return out

    def _write(self, name, samples, rate=44100, directory=None):
        path = (directory or self.dir) / (name + ".wav")
        try:
            with wave.open(str(path), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                frames = bytearray()
                for value in samples:
                    value = max(-1.0, min(1.0, value))
                    frames += struct.pack("<h", int(value * 32767))
                handle.writeframes(bytes(frames))
        except OSError:
            return False
        return True

    def _ensure_files(self):
        if self._ready:
            return
        self._ready = True
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        builders = {
            "move": lambda: (self._tone(210, 0.045, 0.42, 28, noise=0.55,
                                        slide=0.75)
                              + self._tone(120, 0.035, 0.20, 30, noise=0.2)),
            "capture": lambda: (self._tone(95, 0.12, 0.48, 22, noise=0.72,
                                           slide=0.72)
                                + self._tone(70, 0.16, 0.30, 18, noise=0.4)),
            "castle": lambda: (self._tone(200, 0.045, 0.4, 28, noise=0.5)
                               + [0.0] * 2200
                               + self._tone(230, 0.05, 0.4, 28, noise=0.5)),
            "check": lambda: (self._tone(880, 0.085, 0.42, 7, slide=1.02)
                              + [0.0] * 900
                              + self._tone(1175, 0.13, 0.38, 6)),
            "promote": lambda: sum(
                (self._tone(f, 0.075, 0.32, 6) for f in
                 (523, 659, 784, 1047)), []),
            "win": lambda: sum(
                (self._tone(f, 0.16, 0.30, 4) for f in
                 (523, 659, 784, 1047, 1319)), []),
            "lose": lambda: sum(
                (self._tone(f, 0.17, 0.28, 5) for f in
                 (392, 330, 262, 196)), []),
            "draw": lambda: (self._tone(440, 0.12, 0.26, 5)
                             + [0.0] * 900
                             + self._tone(440, 0.16, 0.24, 5)),
            "illegal": lambda: self._tone(120, 0.14, 0.32, 4, noise=0.15,
                                           slide=0.85),
            "notify": lambda: (self._tone(660, 0.07, 0.28, 8)
                               + [0.0] * 600
                               + self._tone(990, 0.09, 0.26, 8)),
        }
        for name in self.NAMES:
            path = self.dir / (name + ".wav")
            if path.is_file() and path.stat().st_size > 44:
                continue
            try:
                self._write(name, builders[name]())
            except Exception:
                pass

    def _ensure_theme_packs(self):
        duolingo = {
            "move": lambda: self._tone(880, 0.045, 0.30, 18, noise=0.05),
            "capture": lambda: (self._tone(440, 0.10, 0.34, 14, noise=0.25)
                                + self._tone(330, 0.08, 0.20, 16)),
            "castle": lambda: (self._tone(660, 0.05, 0.28, 16)
                               + [0.0] * 1500
                               + self._tone(880, 0.06, 0.28, 16)),
            "check": lambda: (self._tone(1175, 0.08, 0.32, 9)
                              + [0.0] * 600
                              + self._tone(1568, 0.10, 0.30, 9)),
            "promote": lambda: sum((self._tone(f, 0.08, 0.30, 5)
                                    for f in (523, 659, 784, 1047)), []),
            "win": lambda: sum((self._tone(f, 0.13, 0.28, 4)
                                for f in (659, 784, 988, 1319)), []),
            "lose": lambda: sum((self._tone(f, 0.14, 0.25, 5)
                                 for f in (392, 330, 262)), []),
            "draw": lambda: (self._tone(523, 0.10, 0.24, 5)
                             + [0.0] * 700 + self._tone(523, 0.12, 0.22, 5)),
            "illegal": lambda: self._tone(196, 0.12, 0.26, 5, noise=0.10),
            "notify": lambda: (self._tone(880, 0.06, 0.28, 8)
                               + [0.0] * 400 + self._tone(1175, 0.08, 0.26, 8)),
        }
        park = {
            "move": lambda: self._tone(170, 0.04, 0.40, 30, noise=0.65),
            "capture": lambda: (self._tone(95, 0.10, 0.44, 24, noise=0.72)
                                + self._tone(70, 0.12, 0.24, 20, noise=0.35)),
            "castle": lambda: (self._tone(180, 0.04, 0.38, 30, noise=0.6)
                               + [0.0] * 1800
                               + self._tone(210, 0.05, 0.38, 30, noise=0.6)),
            "check": lambda: (self._tone(660, 0.08, 0.34, 8)
                              + [0.0] * 700 + self._tone(880, 0.11, 0.30, 7)),
            "promote": lambda: sum((self._tone(f, 0.07, 0.30, 6)
                                    for f in (392, 523, 659, 784)), []),
            "win": lambda: sum((self._tone(f, 0.13, 0.28, 5)
                                for f in (523, 659, 784, 1047)), []),
            "lose": lambda: sum((self._tone(f, 0.14, 0.24, 6)
                                 for f in (392, 330, 262)), []),
            "draw": lambda: (self._tone(440, 0.10, 0.22, 6)
                             + [0.0] * 700 + self._tone(440, 0.12, 0.20, 6)),
            "illegal": lambda: self._tone(120, 0.13, 0.30, 4, noise=0.15),
            "notify": lambda: (self._tone(660, 0.06, 0.28, 8)
                               + [0.0] * 500 + self._tone(990, 0.08, 0.24, 8)),
        }
        for pack, builders in (("duolingo", duolingo), ("park", park)):
            folder = self.dir / pack
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                continue
            for name, builder in builders.items():
                path = folder / (name + ".wav")
                if path.is_file() and path.stat().st_size > 1000:
                    continue
                try:
                    self._write(name, builder(), directory=folder)
                except Exception:
                    pass

    # ---------- playback ----------

    def _find_player(self):
        if self._player is not None:
            return self._player
        if sys.platform.startswith("win"):
            self._player = ("winsound", None)
        elif sys.platform == "darwin" and shutil.which("afplay"):
            self._player = ("afplay", shutil.which("afplay"))
        else:
            for name in ("paplay", "pw-play", "aplay", "ffplay"):
                path = shutil.which(name)
                if path:
                    self._player = (name, path)
                    break
            else:
                self._player = ("none", None)
        return self._player

    def play(self, name):
        if not getattr(self.settings, "sound_enabled", True):
            return
        if name not in self.NAMES:
            return
        pack = getattr(self.settings, "sound_pack", "chesscom")
        pack_dir = self.dir / pack if pack in ("chesscom", "duolingo",
                                               "park") else self.dir
        path = pack_dir / (name + ".wav")
        if not path.is_file():
            path = self.dir / (name + ".wav")
        if not path.is_file():
            return
        kind, player = self._find_player()
        volume = max(0, min(100, int(getattr(self.settings,
                                             "sound_volume", 80))))
        try:
            if kind == "winsound":
                import winsound
                flags = winsound.SND_FILENAME | winsound.SND_ASYNC
                winsound.PlaySound(str(path), flags)
            elif kind == "afplay":
                subprocess.Popen([player, str(path)],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            elif kind == "paplay":
                subprocess.Popen(
                    [player, "--volume=" + str(int(volume / 100 * 65536)),
                     str(path)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif kind == "pw-play":
                subprocess.Popen(
                    [player, "--volume=" + f"{volume / 100:.2f}", str(path)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif kind == "ffplay":
                subprocess.Popen(
                    [player, "-nodisp", "-autoexit", "-loglevel", "quiet",
                     "-volume", str(volume), str(path)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif kind == "aplay":
                subprocess.Popen([player, str(path)],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except Exception:
            pass


def blend(color_a, color_b, t):
    """Mix two #rrggbb colors, t=0 -> a, t=1 -> b."""
    a = color_a.lstrip("#")
    b = color_b.lstrip("#")
    ar, ag, ab = int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16)
    br, bg, bb = int(b[0:2], 16), int(b[2:4], 16), int(b[4:6], 16)
    return "#{:02x}{:02x}{:02x}".format(
        round(ar + (br - ar) * t),
        round(ag + (bg - ag) * t),
        round(ab + (bb - ab) * t),
    )


def round_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    r = max(0, radius)
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **kwargs)


def draw_piece(canvas, x, y, piece, size, tags=(), dim=False):
    """Draw a chess glyph with a thin contrasting outline."""
    glyph = GLYPHS[piece]
    if piece.isupper():
        fill, outline = "#ffffff", "#2f2e2a"
    else:
        fill, outline = "#1b1b1b", "#ece9df"
    if dim:
        fill = blend(fill, "#12110f", 0.55)
        outline = blend(outline, "#12110f", 0.55)
    font = piece_font(size)
    for dx, dy in ((-1, -1), (0, -1), (1, -1), (-1, 0),
                   (1, 0), (-1, 1), (0, 1), (1, 1)):
        canvas.create_text(x + dx, y + dy, text=glyph, font=font,
                           fill=outline, tags=tags)
    canvas.create_text(x, y, text=glyph, font=font, fill=fill, tags=tags)


def draw_chevrons(canvas, cx, cy, half_w, half_h, thickness,
                  color_top=YELLOW, color_bottom=ORANGE):
    """The upgrader logo: two stacked yellow chevrons."""
    canvas.create_line(
        cx - half_w, cy + half_h + 7, cx, cy - half_h + 7,
        cx + half_w, cy + half_h + 7,
        width=thickness, fill=color_bottom, capstyle="butt",
        joinstyle="miter",
    )
    canvas.create_line(
        cx - half_w, cy + half_h - 3, cx, cy - half_h - 3,
        cx + half_w, cy + half_h - 3,
        width=thickness, fill=color_top, capstyle="butt",
        joinstyle="miter",
    )


def square_name(r, c):
    return "abcdefgh"[c] + str(8 - r)


def side_of(piece):
    if piece == ".":
        return None
    return "w" if piece.isupper() else "b"


def opposite(color):
    return "b" if color == "w" else "w"


def inside(r, c):
    return 0 <= r < 8 and 0 <= c < 8


def copy_board(board):
    return [row[:] for row in board]


def initial_board():
    return [
        list("rnbqkbnr"),
        list("pppppppp"),
        list("........"),
        list("........"),
        list("........"),
        list("........"),
        list("PPPPPPPP"),
        list("RNBQKBNR"),
    ]


def plural(n, one, few, many):
    n = abs(int(n)) % 100
    if 11 <= n <= 14:
        return many
    n %= 10
    if n == 1:
        return one
    if 2 <= n <= 4:
        return few
    return many


# ============================================================
# CHESS ENGINE
# ============================================================

def find_king(board, color):
    king = "K" if color == "w" else "k"
    for r in range(8):
        for c in range(8):
            if board[r][c] == king:
                return r, c
    return None


def attacked(board, r, c, by):
    # Pawn attacks
    pawn = "P" if by == "w" else "p"
    pawn_row = r + (1 if by == "w" else -1)
    for dc in (-1, 1):
        nc = c + dc
        if inside(pawn_row, nc) and board[pawn_row][nc] == pawn:
            return True

    # Knights
    knight = "N" if by == "w" else "n"
    for dr, dc in KNIGHT_STEPS:
        nr, nc = r + dr, c + dc
        if inside(nr, nc) and board[nr][nc] == knight:
            return True

    # King (also catches adjacent kings)
    king = "K" if by == "w" else "k"
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            nr, nc = r + dr, c + dc
            if inside(nr, nc) and board[nr][nc] == king:
                return True

    # Sliding pieces
    for dr, dc in RAYS:
        nr, nc = r + dr, c + dc
        while inside(nr, nc):
            piece = board[nr][nc]
            if piece != ".":
                if side_of(piece) == by:
                    kind = piece.upper()
                    if kind == "Q":
                        return True
                    if kind == "R" and (dr == 0 or dc == 0):
                        return True
                    if kind == "B" and dr != 0 and dc != 0:
                        return True
                break
            nr += dr
            nc += dc

    return False


def in_check(board, color):
    king = find_king(board, color)
    if king is None:
        return True
    return attacked(board, king[0], king[1], opposite(color))


class GameSettings:
    def __init__(self):
        self.reset()

    def reset(self):
        self.upgrader_enabled = True
        self.failed_capture_enabled = True
        self.show_hints = True
        self.show_coords = True
        self.chances = dict(DEFAULT_CHANCES)
        self.failed_capture_chance = DEFAULT_FAILED_CAPTURE
        self.cooldown = DEFAULT_COOLDOWN
        self.time_stop_enabled = False
        self.ui_scale = 100
        # Sound / animation packs
        self.sound_enabled = True
        self.sound_volume = 80
        self.sound_pack = "chesscom"
        self.animations_enabled = True
        self.animation_pack = "chesscom"
        self.animation_ms = 150
        # Four-player free-for-all
        self.four_map = "classic_cross_14"
        self.four_auto_queen = True
        self.four_points = True
        self.four_castling = True
        self.four_double_pawn = True
        self.four_en_passant = True


class ChessGame:
    def __init__(self):
        self.reset()

    # ---------- setup ----------

    def reset(self):
        self.board = initial_board()
        self.turn = "w"
        self.castling = set("KQkq")
        self.en_passant = None
        self.cooldown = {"w": 0, "b": 0}
        self.time_stop_enabled = False
        self.time_stop_charge = {"w": 0, "b": 0}
        self.time_stop_active = None
        self.time_stop_left = 0
        self.last_move = set()
        self.game_over = False
        self.result = None
        self.winner = None
        self.check = False
        self.halfmove_clock = 0
        self.position_counts = {}
        self._record_position()
        self.evaluate_status()

    def _position_key(self):
        return (
            "".join("".join(row) for row in self.board),
            self.turn,
            frozenset(self.castling),
            self.en_passant,
        )

    def _record_position(self):
        key = self._position_key()
        self.position_counts[key] = self.position_counts.get(key, 0) + 1

    # ---------- move generation ----------

    def pseudo_moves(self, color, board=None):
        b = self.board if board is None else board
        moves = []

        def add(r, c, nr, nc, special=None):
            if not inside(nr, nc):
                return
            target = b[nr][nc]
            if side_of(target) == color:
                return
            if target != "." and target.upper() == "K":
                return
            moves.append((r, c, nr, nc, special))

        for r in range(8):
            for c in range(8):
                piece = b[r][c]
                if side_of(piece) != color:
                    continue
                kind = piece.upper()

                if kind == "P":
                    direction = -1 if color == "w" else 1
                    start = 6 if color == "w" else 1
                    nr = r + direction

                    if inside(nr, c) and b[nr][c] == ".":
                        add(r, c, nr, c)
                        if r == start:
                            nr2 = nr + direction
                            if inside(nr2, c) and b[nr2][c] == ".":
                                add(r, c, nr2, c)

                    for dc in (-1, 1):
                        nc = c + dc
                        if not inside(nr, nc):
                            continue
                        target = b[nr][nc]
                        if target != "." and side_of(target) != color:
                            add(r, c, nr, nc)
                        elif self.en_passant == (nr, nc):
                            victim = b[r][nc]
                            expected = "p" if color == "w" else "P"
                            if victim == expected:
                                add(r, c, nr, nc, "ep")

                elif kind == "N":
                    for dr, dc in KNIGHT_STEPS:
                        add(r, c, r + dr, c + dc)

                elif kind in ("B", "R", "Q"):
                    directions = []
                    if kind in ("B", "Q"):
                        directions += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
                    if kind in ("R", "Q"):
                        directions += [(-1, 0), (1, 0), (0, -1), (0, 1)]

                    for dr, dc in directions:
                        nr, nc = r + dr, c + dc
                        while inside(nr, nc):
                            target = b[nr][nc]
                            if side_of(target) == color:
                                break
                            if target != ".":
                                add(r, c, nr, nc)
                                break
                            add(r, c, nr, nc)
                            nr += dr
                            nc += dc

                elif kind == "K":
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            if dr or dc:
                                add(r, c, r + dr, c + dc)

                    home = 7 if color == "w" else 0
                    enemy = opposite(color)
                    if (r, c) == (home, 4) and not in_check(b, color):
                        king_right = "K" if color == "w" else "k"
                        queen_right = "Q" if color == "w" else "q"
                        rook = "R" if color == "w" else "r"

                        if (
                            king_right in self.castling
                            and b[home][5] == "." and b[home][6] == "."
                            and b[home][7] == rook
                            and not attacked(b, home, 5, enemy)
                            and not attacked(b, home, 6, enemy)
                        ):
                            add(r, c, home, 6, "castle")

                        if (
                            queen_right in self.castling
                            and b[home][1] == "." and b[home][2] == "."
                            and b[home][3] == "."
                            and b[home][0] == rook
                            and not attacked(b, home, 3, enemy)
                            and not attacked(b, home, 2, enemy)
                        ):
                            add(r, c, home, 2, "castle")

        return moves

    def simulate(self, move, board=None):
        b = self.board if board is None else board
        r, c, nr, nc, special = move
        result = copy_board(b)
        piece = result[r][c]
        result[r][c] = "."

        if special == "ep":
            result[r][nc] = "."
        elif special == "castle":
            if nc == 6:
                result[nr][5] = result[nr][7]
                result[nr][7] = "."
            else:
                result[nr][3] = result[nr][0]
                result[nr][0] = "."

        if piece.upper() == "P" and nr in (0, 7):
            piece = "Q" if piece.isupper() else "q"

        result[nr][nc] = piece
        return result

    def legal_moves(self, color=None, board=None):
        color = self.turn if color is None else color
        b = self.board if board is None else board
        result = []
        for move in self.pseudo_moves(color, b):
            if not in_check(self.simulate(move, b), color):
                result.append(move)
        return result

    # ---------- state ----------

    def remove_rook_right(self, r, c):
        rights = {(7, 0): "Q", (7, 7): "K", (0, 0): "q", (0, 7): "k"}
        right = rights.get((r, c))
        if right:
            self.castling.discard(right)

    def can_remove(self, r, c):
        piece = self.board[r][c]
        if side_of(piece) != self.turn or piece.upper() == "K":
            return False
        test = copy_board(self.board)
        test[r][c] = "."
        return not in_check(test, self.turn)

    def upgradable_squares(self):
        result = []
        for r in range(8):
            for c in range(8):
                piece = self.board[r][c]
                if side_of(piece) != self.turn or piece.upper() == "K":
                    continue
                if self.can_remove(r, c):
                    result.append((r, c, piece))
        return result

    def is_capture(self, move):
        _, _, nr, nc, special = move
        return self.board[nr][nc] != "." or special == "ep"

    def material_balance(self):
        score = 0
        for row in self.board:
            for piece in row:
                if piece == ".":
                    continue
                value = VALUE[piece.upper()]
                score += value if piece.isupper() else -value
        return score

    def _insufficient_material(self):
        minors = []
        bishops = []
        for r in range(8):
            for c in range(8):
                piece = self.board[r][c]
                if piece == "." or piece.upper() == "K":
                    continue
                if piece.upper() in ("B", "N"):
                    minors.append((r, c, piece))
                    if piece.upper() == "B":
                        bishops.append((r, c, piece))
                else:
                    return False

        if not minors:
            return True
        if len(minors) == 1 and minors[0][2].upper() in ("B", "N"):
            return True
        if len(minors) == 2 and len(bishops) == 2:
            (r1, c1, p1), (r2, c2, p2) = bishops
            if side_of(p1) != side_of(p2) and (r1 + c1) % 2 == (r2 + c2) % 2:
                return True
        return False

    def evaluate_status(self):
        moves = self.legal_moves(self.turn)
        self.check = in_check(self.board, self.turn)
        self.game_over = False
        self.result = None
        self.winner = None

        if not moves:
            self.game_over = True
            if self.check:
                self.result = "checkmate"
                self.winner = opposite(self.turn)
            else:
                self.result = "stalemate"
            return

        if self._insufficient_material():
            self.game_over = True
            self.result = "material"
            return

        if self.halfmove_clock >= 100:
            self.game_over = True
            self.result = "fifty"
            return

        if self.position_counts.get(self._position_key(), 0) >= 3:
            self.game_over = True
            self.result = "repetition"
            return

    def finish_turn(self, decrease_cooldown=True, evaluate=True):
        if decrease_cooldown and self.cooldown[self.turn] > 0:
            self.cooldown[self.turn] -= 1
        self.turn = opposite(self.turn)
        self._record_position()
        if evaluate:
            self.evaluate_status()

    # ---------- time stop ----------

    def time_stop_moves(self, color=None):
        """Moves granted by a time stop: 2, then +1 per 2 extra charge."""
        color = self.turn if color is None else color
        charge = max(0, int(self.time_stop_charge.get(color, 0)))
        if charge < 4:
            return 0
        return 2 + (charge - 4) // 2

    def time_stop_available(self, color=None):
        color = self.turn if color is None else color
        if not self.time_stop_enabled or self.game_over:
            return False
        if self.time_stop_active is not None or color != self.turn:
            return False
        if find_king(self.board, color) is None:
            return False
        return (self.time_stop_moves(color) > 0
                and bool(self.legal_moves(color)))

    def activate_time_stop(self):
        if not self.time_stop_available():
            return 0
        color = self.turn
        moves = self.time_stop_moves(color)
        self.time_stop_charge[color] = 0
        self.time_stop_active = color
        self.time_stop_left = moves
        return moves

    def cancel_time_stop(self, pass_turn=True):
        if self.time_stop_active is None:
            return
        owner = self.time_stop_active
        self.time_stop_active = None
        self.time_stop_left = 0
        if pass_turn and self.turn == owner and not self.game_over:
            self.turn = opposite(owner)
            self._record_position()
            self.evaluate_status()

    def _finish_action_with_time_stop(self, mover, decrease_cooldown=True,
                                      evaluate=True):
        """Finish a move/upgrade, keeping the turn during a time stop.

        The opponent is checked for mate/stalemate first, because the
        stopped player may deliver mate in the middle of their run.
        """
        if self.time_stop_enabled and self.time_stop_active == mover:
            if decrease_cooldown and self.cooldown[mover] > 0:
                self.cooldown[mover] -= 1
            self.time_stop_left = max(0, self.time_stop_left - 1)
            opponent = opposite(mover)
            if not self.legal_moves(opponent):
                self.time_stop_active = None
                self.time_stop_left = 0
                self.turn = opponent
            elif self.time_stop_left > 0 and self.legal_moves(mover):
                self.turn = mover
            else:
                self.time_stop_active = None
                self.time_stop_left = 0
                self.turn = opponent
            self._record_position()
            if evaluate:
                self.evaluate_status()
            if self.game_over:
                self.time_stop_active = None
                self.time_stop_left = 0
            return

        if self.time_stop_active is not None:
            self.time_stop_active = None
            self.time_stop_left = 0
        self.finish_turn(decrease_cooldown=decrease_cooldown,
                         evaluate=evaluate)
        if self.time_stop_enabled and not self.game_over:
            self.time_stop_charge[mover] += 1

    # ---------- actions ----------

    def make_move(self, move, evaluate=True, promotion="Q"):
        r, c, nr, nc, special = move
        piece = self.board[r][c]
        was_pawn = piece.upper() == "P"
        target = self.board[nr][nc]
        captured = target != "." or special == "ep"

        self.remove_rook_right(r, c)
        if target != ".":
            self.remove_rook_right(nr, nc)

        if piece.upper() == "K":
            if piece.isupper():
                self.castling.discard("K")
                self.castling.discard("Q")
            else:
                self.castling.discard("k")
                self.castling.discard("q")

        self.board[r][c] = "."

        if special == "ep":
            self.board[r][nc] = "."
        elif special == "castle":
            if nc == 6:
                self.board[nr][5] = self.board[nr][7]
                self.board[nr][7] = "."
            else:
                self.board[nr][3] = self.board[nr][0]
                self.board[nr][0] = "."

        promoted = False
        promotion_kind = None
        if was_pawn and nr in (0, 7):
            promotion_kind = (promotion or "Q").upper()
            if promotion_kind not in ("Q", "R", "B", "N"):
                promotion_kind = "Q"
            piece = promotion_kind if piece.isupper() else promotion_kind.lower()
            promoted = True

        self.board[nr][nc] = piece

        squares = {(r, c), (nr, nc)}
        if special == "castle":
            if nc == 6:
                squares |= {(nr, 7), (nr, 5)}
            else:
                squares |= {(nr, 0), (nr, 3)}
        self.last_move = squares

        self.en_passant = None
        if was_pawn and abs(nr - r) == 2:
            self.en_passant = ((r + nr) // 2, c)

        if was_pawn or captured:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1

        self._finish_action_with_time_stop(
            self.turn, decrease_cooldown=True, evaluate=evaluate,
        )
        return {
            "captured": captured,
            "promoted": promoted,
            "promotion": promotion_kind,
            "castle": special == "castle",
            "check": self.check,
            "game_over": self.game_over,
            "result": self.result,
            "winner": self.winner,
        }

    def fail_capture(self, move):
        """The attacking piece vanishes; the target survives."""
        r, c, nr, nc, special = move
        if not self.is_capture(move):
            return False
        piece = self.board[r][c]
        if piece == "." or piece.upper() == "K":
            return False

        test = copy_board(self.board)
        test[r][c] = "."
        if in_check(test, self.turn):
            return False

        self.remove_rook_right(r, c)
        self.board[r][c] = "."
        self.en_passant = None
        self.last_move = set()
        self.halfmove_clock = 0
        self._finish_action_with_time_stop(self.turn)
        return True

    def do_upgrade(self, r, c, kind, success, cooldown=3):
        if kind not in CHANCE_KEYS:
            return False
        if kind == "P" and r in (0, 7):
            return False

        piece = self.board[r][c]
        color = self.turn
        if side_of(piece) != color or piece.upper() == "K":
            return False
        # Swapping a piece for the same kind changes nothing and would still
        # burn the turn/cooldown, so it is not a legal upgrade.
        if piece.upper() == kind:
            return False

        test = copy_board(self.board)
        test[r][c] = "."
        if in_check(test, color):
            return False

        self.remove_rook_right(r, c)
        if success:
            self.board[r][c] = kind if color == "w" else kind.lower()
        else:
            self.board[r][c] = "."

        self.en_passant = None
        self.last_move = set()
        self.halfmove_clock = 0
        self.cooldown[color] = max(0, int(cooldown))
        self._finish_action_with_time_stop(
            color, decrease_cooldown=False,
        )
        return True

    # ---------- network serialization ----------

    def to_state(self):
        counts = []
        for key, amount in self.position_counts.items():
            board_key, turn, castling, ep = key
            counts.append([[board_key, turn, sorted(castling),
                            list(ep) if ep else None], amount])
        return {
            "kind": "2p",
            "board": ["".join(row) for row in self.board],
            "turn": self.turn,
            "castling": sorted(self.castling),
            "en_passant": list(self.en_passant) if self.en_passant else None,
            "cooldown": dict(self.cooldown),
            "last_move": [list(square) for square in self.last_move],
            "game_over": self.game_over,
            "result": self.result,
            "winner": self.winner,
            "check": self.check,
            "halfmove_clock": self.halfmove_clock,
            "position_counts": counts,
            "time_stop_enabled": bool(self.time_stop_enabled),
            "time_stop_charge": dict(self.time_stop_charge),
            "time_stop_active": self.time_stop_active,
            "time_stop_left": int(self.time_stop_left),
        }

    def load_state(self, state):
        self.board = [list(row) for row in state["board"]]
        self.turn = state["turn"]
        self.castling = set(state.get("castling") or [])
        ep = state.get("en_passant")
        self.en_passant = tuple(ep) if ep else None
        self.cooldown = {k: int(v) for k, v in state["cooldown"].items()}
        self.last_move = {tuple(square) for square in
                          state.get("last_move") or []}
        self.game_over = bool(state.get("game_over"))
        self.result = state.get("result")
        self.winner = state.get("winner")
        self.check = bool(state.get("check"))
        self.halfmove_clock = int(state.get("halfmove_clock", 0))
        self.position_counts = {}
        for raw_key, amount in state.get("position_counts") or []:
            board_key, turn, castling, ep = raw_key
            key = (board_key, turn, frozenset(castling),
                   tuple(ep) if ep else None)
            self.position_counts[key] = int(amount)
        self.time_stop_enabled = bool(state.get("time_stop_enabled", False))
        raw_charge = state.get("time_stop_charge") or {}
        self.time_stop_charge = {
            color: max(0, int(raw_charge.get(color, 0)))
            for color in ("w", "b")
        }
        active = state.get("time_stop_active")
        self.time_stop_active = active if active in ("w", "b") else None
        self.time_stop_left = max(0, int(state.get("time_stop_left", 0)))
        if self.time_stop_active is None:
            self.time_stop_left = 0


# ============================================================
# FOUR-PLAYER FREE-FOR-ALL
# ============================================================

FOUR_COLORS = ("R", "B", "Y", "G")
FOUR_NAMES = {
    "R": "Красные", "B": "Синие", "Y": "Жёлтые", "G": "Зелёные",
    "P": "Фиолетовые",
}
FOUR_HEX = {
    "R": "#e2584c", "B": "#4f8df7", "Y": "#ffd400", "G": "#81b64c",
    "P": "#b174e8",
}
FOUR_DARK = {
    "R": "#8f3129", "B": "#28508f", "Y": "#8a7400", "G": "#4b7026",
    "P": "#623d86",
}
FOUR_BACK = ("R", "N", "B", "Q", "K", "B", "N", "R")
FOUR_BACK_KQ = ("R", "N", "B", "K", "Q", "B", "N", "R")
FOUR_BACK_6 = ("R", "N", "B", "Q", "K", "N")
FOUR_BACK_5 = ("R", "N", "B", "Q", "K")
FOUR_PIECE_VALUE = {"P": 1, "N": 3, "B": 5, "R": 5, "Q": 9, "K": 0}


def _seq(a, b):
    return tuple(range(a, b + 1))


def _seat(color, rows, cols, playable, edge=None, offset=0, pieces=None,
          back=None, pawns=None, direction=None, promo_line=None,
          castling=None, setup=None):
    """One army. Coordinates are board (row, col); direction is (dr, dc)."""
    if setup is None:
        if edge not in ("top", "bottom", "left", "right"):
            raise ValueError("seat needs an edge or an explicit setup")
        pieces = tuple(pieces or (FOUR_BACK if edge in ("top", "right")
                                  else FOUR_BACK_KQ))
        n = len(pieces)
        if n < 1:
            raise ValueError("empty army")
        if edge == "top":
            back = [(0, offset + i) for i in range(n)]
            pawns = [(1, offset + i) for i in range(n)]
            direction = (1, 0)
            line = ("row", 7)
        elif edge == "bottom":
            back = [(rows - 1, offset + i) for i in range(n)]
            pawns = [(rows - 2, offset + i) for i in range(n)]
            direction = (-1, 0)
            line = ("row", rows - 8)
        elif edge == "left":
            back = [(offset + i, 0) for i in range(n)]
            pawns = [(offset + i, 1) for i in range(n)]
            direction = (0, 1)
            line = ("col", 7)
        else:
            back = [(offset + i, cols - 1) for i in range(n)]
            pawns = [(offset + i, cols - 2) for i in range(n)]
            direction = (0, -1)
            line = ("col", cols - 8)
        setup = ([(r, c, kind) for (r, c), kind in zip(back, pieces)]
                 + [(r, c, "P") for r, c in pawns])
        if promo_line is None:
            promo_line = line
    else:
        setup = list(setup)
        if back is None:
            # Keep an explicit back line only when it is a real 8-wide rank.
            back = []
        if pawns is None:
            pawns = [(r, c) for r, c, kind in setup if kind == "P"]
        if direction is None:
            direction = (1, 0)
        if promo_line is None:
            promo_line = ("row", 0)
    line_kind, line_no = promo_line
    if line_kind == "row":
        promo = {(r, c) for r, c in playable if r == line_no}
    else:
        promo = {(r, c) for r, c in playable if c == line_no}
    back = tuple(back)
    pawns = tuple(pawns)
    if castling is None:
        castling = len(back) == 8
    return {
        "color": color,
        "dir": direction,
        "back": back,
        "pawns": pawns,
        "promo": promo,
        "setup": setup,
        "home": set(back) | set(pawns),
        "castling": bool(castling),
    }


def _variant(vid, label, rows, cols, playable, seats, note=""):
    return {
        "label": label,
        "rows": rows,
        "cols": cols,
        "size": max(rows, cols),
        "playable": set(playable),
        "seats": seats,
        "players": len(seats),
        "note": note,
    }


def _cut_corners(rows, cols, cut):
    playable = set()
    for r in range(rows):
        for c in range(cols):
            if (r < cut or r >= rows - cut) and (c < cut or c >= cols - cut):
                continue
            playable.add((r, c))
    return playable


def _t2(vid, label, rows, cols, cut, inset):
    playable = _cut_corners(rows, cols, cut)
    seats = [
        _seat("R", rows, cols, playable, edge="top", offset=inset,
              pieces=FOUR_BACK),
        _seat("B", rows, cols, playable, edge="right", offset=inset,
              pieces=FOUR_BACK),
        _seat("Y", rows, cols, playable, edge="bottom", offset=inset,
              pieces=FOUR_BACK_KQ),
        _seat("G", rows, cols, playable, edge="left", offset=inset,
              pieces=FOUR_BACK_KQ),
    ]
    return _variant(vid, label, rows, cols, playable, seats)


def _rect(vid, label, rows, cols, armies_per_side=2):
    playable = {(r, c) for r in range(rows) for c in range(cols)}
    seats = []
    top_colors = ("R", "Y")
    bottom_colors = ("B", "G")
    for i in range(armies_per_side):
        offset = (cols - 8 * armies_per_side) // 2 + 8 * i
        seats.append(_seat(top_colors[i], rows, cols, playable,
                           edge="top", offset=offset, pieces=FOUR_BACK))
        seats.append(_seat(bottom_colors[i], rows, cols, playable,
                           edge="bottom", offset=offset,
                           pieces=FOUR_BACK_KQ))
    return _variant(vid, label, rows, cols, playable, seats)


def _rB(vid, label, rows, cols, cut, armies, army_width=8, pieces=None):
    """Edge armies on a rectangle with optional cut corners."""
    top = [False] * cols
    bottom = [False] * cols
    left = [False] * rows
    right = [False] * rows
    for edge, offset, _color in armies:
        line = {"top": top, "bottom": bottom,
                "left": left, "right": right}[edge]
        for i in range(offset, offset + army_width):
            line[i] = True
    playable = {(r, c) for r in range(rows) for c in range(cols)}
    for e in range(cut):
        for c in range(cols):
            if not top[c]:
                playable.discard((e, c))
            if not bottom[c]:
                playable.discard((rows - 1 - e, c))
        for r in range(rows):
            if not left[r]:
                playable.discard((r, e))
            if not right[r]:
                playable.discard((r, cols - 1 - e))
    seats = []
    for edge, offset, color in armies:
        pcs = tuple(pieces or (FOUR_BACK if edge in ("top", "right")
                               else FOUR_BACK_KQ))
        if edge in ("bottom", "left"):
            pcs = tuple(reversed(pcs))
        seats.append(_seat(color, rows, cols, playable, edge=edge,
                           offset=offset, pieces=pcs,
                           castling=(army_width == 8)))
    return _variant(vid, label, rows, cols, playable, seats)


def _build_four_variants():
    variants = {}
    variants["classic_cross_14"] = _t2(
        "classic_cross_14", "Classic Cross 14×14", 14, 14, 3, 3,
    )
    variants["grand_cross_16"] = _t2(
        "grand_cross_16", "Grand Cross 16×16", 16, 16, 4, 4,
    )
    variants["compact_cross_12"] = _t2(
        "compact_cross_12", "Compact Cross 12×12", 12, 12, 2, 2,
    )
    variants["open_court_14"] = _t2(
        "open_court_14", "Open Court 14×14", 14, 14, 0, 3,
    )
    variants["mini_cross_11"] = _build_mini_cross()
    variants["united_front_16"] = _rect(
        "united_front_16", "United Front 16×8", 8, 16,
    )
    variants["deep_front_16"] = _rect(
        "deep_front_16", "Deep Front 16×10", 10, 16,
    )
    variants["broad_front_24"] = _rect(
        "broad_front_24", "Broad Front 24×10", 10, 24,
    )
    variants["center_court_8"] = _rB(
        "center_court_8", "Center Court 8×8", 8, 8, 0,
        [("top", 0, "R"), ("right", 0, "B"),
         ("bottom", 2, "Y"), ("left", 2, "G")],
        army_width=6, pieces=FOUR_BACK_6,
    )
    variants["four_corners_8"] = _rB(
        "four_corners_8", "Four Corners 8×8", 8, 8, 0,
        [("top", 4, "R"), ("right", 4, "B"),
         ("bottom", 0, "Y"), ("left", 0, "G")],
        army_width=4, pieces=("K", "B", "N", "R"),
    )
    variants["corner_kings_8"] = _rB(
        "corner_kings_8", "Corner Kings 8×8", 8, 8, 0,
        [("top", 4, "R"), ("right", 4, "B"),
         ("bottom", 0, "Y"), ("left", 0, "G")],
        army_width=4, pieces=("R", "B", "N", "K"),
    )
    variants["twin_queens_14"] = _build_twin_queens()
    variants["octagon_cross_24"] = _rB(
        "octagon_cross_24", "Octagon Cross 24×24", 24, 24, 3,
        [("top", 8, "R"), ("right", 8, "B"),
         ("bottom", 8, "Y"), ("left", 8, "G")],
    )
    variants["hexagon_cross_24"] = _rB(
        "hexagon_cross_24", "Hexagon Cross 24×16", 16, 24, 3,
        [("top", 8, "R"), ("right", 4, "B"),
         ("bottom", 8, "Y"), ("left", 4, "G")],
    )
    # Three-player rooms use three of the four arms; the unused wing
    # stays open as flanking space. The site itself has no 3P format,
    # so these are original variants built on the same rules.
    for base_id, vid, label in (
            ("classic_cross_14", "classic_cross_3p",
             "Classic Cross 3P 14×14"),
            ("compact_cross_12", "compact_cross_3p",
             "Compact Cross 3P 12×12")):
        base = variants[base_id]
        seats = [seat for seat in base["seats"] if seat["color"] != "G"]
        variants[vid] = _variant(
            vid, label, base["rows"], base["cols"],
            base["playable"], seats, note="3 армии",
        )
    variants["fortress_16"] = _build_fortress()
    variants["stronghold_18"] = _build_stronghold()
    variants["citadel_18"] = _build_citadel()
    for v in variants.values():
        # Extra served queens added after the base seat must be in home too.
        for seat in v["seats"]:
            seat["home"] = set(seat["home"])
            seat["promo"] &= set(v["playable"])
            for r, c, _kind in seat["setup"]:
                if (r, c) not in v["playable"]:
                    raise ValueError(
                        f"{v['label']}: setup {(r, c)} outside board "
                        f"({v['rows']}x{v['cols']})"
                    )
    return variants


def _build_mini_cross():
    rows = cols = 11
    playable = _cut_corners(rows, cols, 3)
    seats = [
        _seat("R", rows, cols, playable, edge="top", offset=3,
              pieces=FOUR_BACK_5, castling=False),
        _seat("B", rows, cols, playable, edge="right", offset=3,
              pieces=FOUR_BACK_5, castling=False),
        _seat("Y", rows, cols, playable, edge="bottom", offset=3,
              pieces=("R", "N", "B", "K", "Q"), castling=False),
        _seat("G", rows, cols, playable, edge="left", offset=3,
              pieces=("R", "N", "B", "K", "Q"), castling=False),
    ]
    return _variant("mini_cross_11", "Mini Cross 11×11",
                     rows, cols, playable, seats)


def _build_twin_queens():
    v = _t2("twin_queens_14", "Twin Queens 14×14", 14, 14, 3, 3)
    pits = ((4, 8), (4, 9), (8, 9), (9, 9), (9, 5), (9, 4),
            (5, 4), (4, 4))
    v["playable"] -= set(pits)
    extra = {
        "R": ((2, 6), (2, 7)),
        "B": ((6, 11), (7, 11)),
        "Y": ((11, 6), (11, 7)),
        "G": ((6, 2), (7, 2)),
    }
    for seat in v["seats"]:
        for r, c in extra[seat["color"]]:
            seat["setup"].append((r, c, "Q"))
            seat["home"].add((r, c))
        seat["promo"] &= v["playable"]
    return v


def _build_fortress():
    rows = cols = 16
    playable = _cut_corners(rows, cols, 4)
    seats = [
        _seat("R", rows, cols, playable, edge="top", offset=4,
              pieces=FOUR_BACK),
        _seat("B", rows, cols, playable, edge="right", offset=4,
              pieces=FOUR_BACK),
        _seat("Y", rows, cols, playable, edge="bottom", offset=4,
              pieces=FOUR_BACK_KQ),
        _seat("G", rows, cols, playable, edge="left", offset=4,
              pieces=FOUR_BACK_KQ),
    ]
    back = [(8, 4 + i) for i in range(8)]
    pawns = [(7, 4 + i) for i in range(8)]
    setup = ([(r, c, kind) for (r, c), kind in zip(back, FOUR_BACK)]
             + [(r, c, "P") for r, c in pawns])
    seats.append(_seat("P", rows, cols, playable, setup=setup,
                       back=back, pawns=pawns, direction=(-1, 0),
                       promo_line=("row", 1), castling=True))
    return _variant("fortress_16", "Fortress 16×16 (5 игроков)",
                     rows, cols, playable, seats,
                     note="Пятая армия в центре")


def _build_stronghold():
    rows = cols = 18
    playable = {(r, c) for r in range(rows) for c in range(cols)}
    seats = [
        _seat("R", rows, cols, playable, edge="top", offset=5,
              pieces=FOUR_BACK, promo_line=("row", 7)),
        _seat("B", rows, cols, playable, edge="right", offset=5,
              pieces=FOUR_BACK, promo_line=("col", 10)),
        _seat("Y", rows, cols, playable, edge="bottom", offset=5,
              pieces=FOUR_BACK_KQ, promo_line=("row", 10)),
        _seat("G", rows, cols, playable, edge="left", offset=5,
              pieces=FOUR_BACK_KQ, promo_line=("col", 7)),
    ]
    setup = [
        (10, 7, "R"), (10, 8, "N"), (10, 9, "N"), (10, 10, "R"),
        (9, 8, "K"), (9, 9, "Q"), (8, 8, "B"), (8, 9, "B"),
        *[(r, c, "P") for r, c in
          ((7, 7), (7, 8), (7, 9), (7, 10),
           (8, 7), (9, 7), (8, 10), (9, 10))],
    ]
    seats.append(_seat("P", rows, cols, playable, setup=setup,
                       direction=(-1, 0), promo_line=("row", 0),
                       castling=False))
    return _variant("stronghold_18", "Stronghold 18×18 (5 игроков)",
                     rows, cols, playable, seats,
                     note="Пятая армия в бункере")


def _build_citadel():
    rows = cols = 18
    playable = {(r, c) for r in range(rows) for c in range(cols)}
    seats = [
        _seat("R", rows, cols, playable, edge="top", offset=5,
              pieces=FOUR_BACK, promo_line=("row", 7)),
        _seat("B", rows, cols, playable, edge="right", offset=5,
              pieces=FOUR_BACK, promo_line=("col", 10)),
        _seat("Y", rows, cols, playable, edge="bottom", offset=5,
              pieces=FOUR_BACK_KQ, promo_line=("row", 10)),
        _seat("G", rows, cols, playable, edge="left", offset=5,
              pieces=FOUR_BACK_KQ, promo_line=("col", 7)),
    ]
    ring = [
        (11, 6, "R"), (11, 7, "N"), (11, 8, "K"),
        (11, 9, "Q"), (11, 10, "N"), (11, 11, "R"),
        (10, 6, "B"), (10, 11, "B"),
        *[(r, c, "P") for r in (6, 7, 8, 9) for c in (6, 11)],
        *[(6, c, "P") for c in (7, 8, 9, 10)],
    ]
    seats.append(_seat("P", rows, cols, playable, setup=ring,
                       direction=(-1, 0), promo_line=("row", 0),
                       castling=False))
    return _variant("citadel_18", "Citadel 18×18 (5 игроков)",
                     rows, cols, playable, seats,
                     note="Пятая армия кольцом")


FOUR_VARIANTS = _build_four_variants()


class FourPlayerGame:
    """Free-for-all four-player chess on a cross-shaped board.

    The default board is the 14x14 Classic Cross: an 8x8 centre plus a
    three-rank wing on each side. Each army follows normal chess movement;
    pawns promote on their owner's eighth rank (the far side of the centre).
    """

    def __init__(self, variant="classic_cross_14"):
        self.variant = variant if variant in FOUR_VARIANTS else "classic_cross_14"
        self.reset()

    def reset(self):
        info = FOUR_VARIANTS[self.variant]
        self.rows = int(info["rows"])
        self.cols = int(info["cols"])
        self.size = int(info["size"])
        self.playable = set(info["playable"])
        self.seats = list(info["seats"])
        self.seat_map = {seat["color"]: seat for seat in self.seats}
        self.colors = [seat["color"] for seat in self.seats]
        self.board = [["." for _ in range(self.cols)]
                      for _ in range(self.rows)]
        self.active = list(self.colors)
        self.eliminated = []
        self.turn_index = 0
        self.points = {color: 0 for color in self.colors}
        self.castling = {
            color: ({"L", "R"} if seat["castling"] else set())
            for color, seat in self.seat_map.items()
        }
        self.en_passant = None
        self.en_passant_capture = None
        self.last_move = set()
        self.promoted = set()
        self.check = set()
        self.game_over = False
        self.result = None
        self.winner = None
        self.last_mover = None
        self.halfmove_laps = 0
        self.double_pawn = True
        self.en_passant_enabled = True
        self.castling_enabled = True
        self.auto_queen = True
        self.points_enabled = True
        self._setup_armies()

    def _playable_squares(self):
        return set(FOUR_VARIANTS[self.variant]["playable"])

    def inside(self, r, c):
        return (r, c) in self.playable

    def _setup_armies(self):
        for seat in self.seats:
            color = seat["color"]
            for r, c, kind in seat["setup"]:
                self.board[r][c] = color + kind

    # ---------- helpers ----------

    def current(self):
        return self.colors[self.turn_index]

    def owner(self, cell):
        return cell[0] if cell and cell != "." else None

    def kind(self, cell):
        return cell[1] if cell and cell != "." else None

    def enemy(self, color, other):
        return other != color

    def _next_index(self, index):
        for step in range(1, len(self.colors) + 1):
            idx = (index + step) % len(self.colors)
            if self.colors[idx] in self.active:
                return idx
        return index

    def _advance_turn(self):
        self.turn_index = self._next_index(self.turn_index)

    def _is_back(self, color, r, c):
        return (r, c) in self.seat_map[color]["back"]

    def _pawn_dir(self, color):
        return self.seat_map[color]["dir"]

    def _pawn_start(self, color, r, c):
        return (r, c) in self.seat_map[color]["pawns"]

    def _promotion_square(self, color, r, c):
        return (r, c) in self.seat_map[color]["promo"]

    def find_king(self, color):
        for r, c in self.playable:
            cell = self.board[r][c]
            if cell != "." and cell[0] == color and cell[1] == "K":
                return r, c
        return None

    def attacked(self, r, c, by_color):
        """Is square (r,c) attacked by an active army `by_color`?"""
        if by_color not in self.active:
            return False
        # Pawns
        dr, dc = self._pawn_dir(by_color)
        for dc_side in (-1, 1):
            if by_color in ("R", "Y"):
                pr, pc = r - dr, c - dc_side
            else:
                pr, pc = r - dc_side, c - dc
            if self.inside(pr, pc):
                cell = self.board[pr][pc]
                if cell != "." and cell[0] == by_color and cell[1] == "P":
                    return True
        # Knights
        for dr2, dc2 in KNIGHT_STEPS:
            nr, nc = r + dr2, c + dc2
            if self.inside(nr, nc):
                cell = self.board[nr][nc]
                if cell != "." and cell[0] == by_color and cell[1] == "N":
                    return True
        # King
        for dr2 in (-1, 0, 1):
            for dc2 in (-1, 0, 1):
                if dr2 == 0 and dc2 == 0:
                    continue
                nr, nc = r + dr2, c + dc2
                if self.inside(nr, nc):
                    cell = self.board[nr][nc]
                    if cell != "." and cell[0] == by_color and cell[1] == "K":
                        return True
        # Sliders
        for dr2, dc2 in RAYS:
            nr, nc = r + dr2, c + dc2
            while self.inside(nr, nc):
                cell = self.board[nr][nc]
                if cell != ".":
                    if cell[0] == by_color:
                        kind = cell[1]
                        if kind == "Q":
                            return True
                        if kind == "R" and (dr2 == 0 or dc2 == 0):
                            return True
                        if kind == "B" and dr2 != 0 and dc2 != 0:
                            return True
                    break
                nr += dr2
                nc += dc2
        return False

    def in_check(self, color):
        if color not in self.active:
            return False
        king = self.find_king(color)
        if king is None:
            return True
        return any(self.attacked(king[0], king[1], other)
                   for other in self.active if other != color)

    # ---------- move generation ----------

    def pseudo_moves(self, color):
        moves = []
        for r, c in self.playable:
            cell = self.board[r][c]
            if cell == "." or cell[0] != color:
                continue
            kind = cell[1]
            if kind == "P":
                moves.extend(self._pawn_moves(color, r, c))
            elif kind == "N":
                for dr, dc in KNIGHT_STEPS:
                    nr, nc = r + dr, c + dc
                    if self._can_land(color, nr, nc):
                        moves.append((r, c, nr, nc, None))
            elif kind == "K":
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = r + dr, c + dc
                        if self._can_land(color, nr, nc):
                            moves.append((r, c, nr, nc, None))
                moves.extend(self._castle_moves(color, r, c))
            elif kind in ("B", "R", "Q"):
                for dr, dc in RAYS:
                    nr, nc = r + dr, c + dc
                    while self.inside(nr, nc):
                        target = self.board[nr][nc]
                        if target == ".":
                            moves.append((r, c, nr, nc, None))
                        else:
                            if target[0] != color:
                                moves.append((r, c, nr, nc, None))
                            break
                        nr += dr
                        nc += dc
        return moves

    def _can_land(self, color, r, c):
        if not self.inside(r, c):
            return False
        target = self.board[r][c]
        return target == "." or target[0] != color

    def _pawn_moves(self, color, r, c):
        moves = []
        dr, dc = self._pawn_dir(color)
        nr, nc = r + dr, c + dc
        if self.inside(nr, nc) and self.board[nr][nc] == ".":
            moves.append((r, c, nr, nc, "promote"
                          if self._promotion_square(color, nr, nc) else None))
            if (self.settings_double_pawn()
                    and self._pawn_start(color, r, c)):
                nr2, nc2 = r + 2 * dr, c + 2 * dc
                if self.inside(nr2, nc2) and self.board[nr2][nc2] == ".":
                    moves.append((r, c, nr2, nc2, "double"))
        # Diagonal captures (and en passant)
        for side in (-1, 1):
            if color in ("R", "Y"):
                nr, nc = r + dr, c + side
            else:
                nr, nc = r + side, c + dc
            if not self.inside(nr, nc):
                continue
            target = self.board[nr][nc]
            if target != "." and target[0] != color:
                moves.append((r, c, nr, nc, "promote"
                              if self._promotion_square(color, nr, nc)
                              else None))
            elif (target == "." and self.settings_en_passant()
                  and self.en_passant == (nr, nc)):
                moves.append((r, c, nr, nc, "ep"))
        return moves

    def settings_double_pawn(self):
        return getattr(self, "double_pawn", True)

    def settings_en_passant(self):
        return getattr(self, "en_passant_enabled", True)

    def _castle_moves(self, color, r, c):
        if not getattr(self, "castling_enabled", True):
            return []
        seat = self.seat_map[color]
        back = seat["back"]
        if color not in self.active or not back or not seat["castling"]:
            return []
        if self.in_check(color):
            return []
        try:
            king_idx = back.index((r, c))
        except ValueError:
            return []
        if self.board[r][c] != color + "K":
            return []
        moves = []
        for step, side, rook_idx in ((-1, "L", 0),
                                     (1, "R", len(back) - 1)):
            if side not in self.castling[color]:
                continue
            rook_r, rook_c = back[rook_idx]
            if self.board[rook_r][rook_c] != color + "R":
                continue
            between = range(king_idx + step, rook_idx, step)
            if any(self.board[back[i][0]][back[i][1]] != "."
                   for i in between):
                continue
            dest_idx = king_idx + 2 * step
            if not 0 <= dest_idx < len(back):
                continue
            path = (back[king_idx + step], back[dest_idx])
            if any(self.attacked(pr, pc, other)
                   for pr, pc in path for other in self.active
                   if other != color):
                continue
            nr, nc = back[dest_idx]
            moves.append((r, c, nr, nc, "castle"))
        return moves

    def _castle_rook_coords(self, color, r, c, nr, nc):
        back = self.seat_map[color]["back"]
        king_idx = back.index((r, c))
        dest_idx = back.index((nr, nc))
        step = 1 if dest_idx > king_idx else -1
        rook_from = back[0] if step < 0 else back[-1]
        rook_to = back[king_idx + step]
        return rook_from, rook_to

    def _simulate(self, move):
        board = [row[:] for row in self.board]
        r, c, nr, nc, special = move
        piece = board[r][c]
        board[r][c] = "."
        if special == "ep":
            capture = self.en_passant_capture
            if capture:
                board[capture[0]][capture[1]] = "."
            else:
                dr, dc = self._pawn_dir(piece[0])
                board[nr - dr][nc - dc] = "."
        elif special == "castle":
            rook_from, rook_to = self._castle_rook_coords(
                piece[0], r, c, nr, nc,
            )
            board[rook_to[0]][rook_to[1]] = board[rook_from[0]][rook_from[1]]
            board[rook_from[0]][rook_from[1]] = "."
        board[nr][nc] = piece
        return board

    def legal_moves(self, color=None):
        color = self.current() if color is None else color
        if color not in self.active:
            return []
        result = []
        for move in self.pseudo_moves(color):
            board = self._simulate(move)
            king = None
            for r, c in self.playable:
                cell = board[r][c]
                if cell != "." and cell[0] == color and cell[1] == "K":
                    king = (r, c)
                    break
            if king is None:
                continue
            if any(self.attacked_with(board, king[0], king[1], other)
                   for other in self.active if other != color):
                continue
            result.append(move)
        return result

    def attacked_with(self, board, r, c, by_color):
        if by_color not in self.active:
            return False
        dr, dc = self._pawn_dir(by_color)
        for side in (-1, 1):
            pr, pc = (r - dr, c - side) if by_color in ("R", "Y") \
                else (r - side, c - dc)
            if self.inside(pr, pc):
                cell = board[pr][pc]
                if cell != "." and cell[0] == by_color and cell[1] == "P":
                    return True
        for dr2, dc2 in KNIGHT_STEPS:
            nr, nc = r + dr2, c + dc2
            if self.inside(nr, nc):
                cell = board[nr][nc]
                if cell != "." and cell[0] == by_color and cell[1] == "N":
                    return True
        for dr2 in (-1, 0, 1):
            for dc2 in (-1, 0, 1):
                if dr2 == 0 and dc2 == 0:
                    continue
                nr, nc = r + dr2, c + dc2
                if self.inside(nr, nc):
                    cell = board[nr][nc]
                    if cell != "." and cell[0] == by_color and cell[1] == "K":
                        return True
        for dr2, dc2 in RAYS:
            nr, nc = r + dr2, c + dc2
            while self.inside(nr, nc):
                cell = board[nr][nc]
                if cell != ".":
                    if cell[0] == by_color:
                        kind = cell[1]
                        if kind == "Q":
                            return True
                        if kind == "R" and (dr2 == 0 or dc2 == 0):
                            return True
                        if kind == "B" and dr2 != 0 and dc2 != 0:
                            return True
                    break
                nr += dr2
                nc += dc2
        return False

    # ---------- actions ----------

    def make_move(self, move, promotion="Q"):
        r, c, nr, nc, special = move
        piece = self.board[r][c]
        if piece == "." or piece[0] != self.current():
            return None
        color = piece[0]
        kind = piece[1]
        was_promoted = (r, c) in self.promoted
        target = self.board[nr][nc]
        captured = target != "." or special == "ep"
        captured_cell = target
        captured_square = (nr, nc)
        if special == "ep":
            captured_square = self.en_passant_capture
            if captured_square is None:
                dr, dc = self._pawn_dir(color)
                captured_square = (nr - dr, nc - dc)
            captured_cell = self.board[captured_square[0]][captured_square[1]]

        # Castling rights are lost when the king/rook moves or a rook is taken.
        if kind == "K":
            self.castling[color].clear()
        elif kind == "R":
            self._drop_rook_right(color, r, c)
        if captured_cell != ".":
            self._drop_rook_right(captured_cell[0], *captured_square)

        self.board[r][c] = "."
        self.promoted.discard((r, c))
        if special == "ep":
            self.board[captured_square[0]][captured_square[1]] = "."
        if special == "castle":
            rook_from, rook_to = self._castle_rook_coords(
                color, r, c, nr, nc,
            )
            self.board[rook_to[0]][rook_to[1]] = \
                self.board[rook_from[0]][rook_from[1]]
            self.board[rook_from[0]][rook_from[1]] = "."

        new_promotion = False
        if kind == "P":
            if special == "double":
                if color in ("R", "Y"):
                    self.en_passant = ((r + nr) // 2, c)
                else:
                    self.en_passant = (r, (c + nc) // 2)
                self.en_passant_capture = (nr, nc)
            else:
                self.en_passant = None
                self.en_passant_capture = None
            if self._promotion_square(color, nr, nc):
                piece = color + ("Q" if getattr(self, "auto_queen", True)
                                 else promotion)
                new_promotion = True
        else:
            self.en_passant = None
            self.en_passant_capture = None
        self.board[nr][nc] = piece

        if captured and getattr(self, "points_enabled", True):
            value = 1 if captured_square in self.promoted else FOUR_PIECE_VALUE.get(
                captured_cell[1], 0)
            self.points[color] += value
        self.promoted.discard(captured_square)
        if was_promoted and not new_promotion:
            self.promoted.add((nr, nc))
        if new_promotion:
            self.promoted.add((nr, nc))
        self.last_move = {(r, c), (nr, nc)}
        if special == "castle":
            rook_from, rook_to = self._castle_rook_coords(
                color, r, c, nr, nc,
            )
            self.last_move |= {rook_from, rook_to}
        self.last_mover = color
        self.halfmove_laps += 1
        if kind == "P" or captured:
            self.halfmove_laps = 0

        self._advance_turn()
        self.evaluate_status()
        return {
            "color": color,
            "captured": captured,
            "captured_cell": captured_cell if captured else None,
            "captured_square": captured_square if captured else None,
            "promoted": new_promotion,
            "castle": special == "castle",
            "check": color in self.check,
            "game_over": self.game_over,
            "winner": self.winner,
        }

    def _drop_rook_right(self, color, r, c):
        back = self.seat_map[color]["back"]
        if not back:
            return
        if (r, c) == back[0]:
            self.castling[color].discard("L")
        elif (r, c) == back[-1]:
            self.castling[color].discard("R")

    def evaluate_status(self):
        self.check = {color for color in self.active if self.in_check(color)}
        if not self.active:
            self.game_over = True
            self.result = "draw"
            return
        if len(self.active) == 1:
            self.game_over = True
            self.winner = self.active[0]
            self.result = "win"
            return

        current = self.current()
        king = self.find_king(current)
        if king is None:
            self.eliminate(current, "checkmate", self.last_mover)
            return
        if not self.legal_moves(current):
            reason = "checkmate" if self.in_check(current) else "stalemate"
            self.eliminate(current, reason, self.last_mover)
            return
        if self.halfmove_laps >= 75:
            self.game_over = True
            self.result = "draw"
            return

    def eliminate(self, color, reason, mover):
        if color not in self.active:
            return
        self.active.remove(color)
        self.eliminated.append((color, reason))
        self.check.discard(color)
        if getattr(self, "points_enabled", True) and mover in self.points \
                and mover != color:
            self.points[mover] += 20
        if len(self.active) <= 1:
            self.game_over = True
            self.winner = self.active[0] if self.active else mover
            self.result = "win" if self.winner else "draw"
        else:
            # Skip the eliminated player's turn.
            self.turn_index = self.turn_index % len(self.colors)
            if self.colors[self.turn_index] not in self.active:
                self._advance_turn()

    # ---------- network serialization ----------

    def to_state(self):
        return {
            "kind": "4p",
            "variant": self.variant,
            "size": self.size,
            "rows": self.rows,
            "cols": self.cols,
            "board": [list(row) for row in self.board],
            "active": list(self.active),
            "eliminated": [list(item) for item in self.eliminated],
            "turn_index": self.turn_index,
            "points": dict(self.points),
            "castling": {color: sorted(sides)
                         for color, sides in self.castling.items()},
            "en_passant": list(self.en_passant) if self.en_passant else None,
            "en_passant_capture": list(self.en_passant_capture)
            if self.en_passant_capture else None,
            "last_move": [list(square) for square in self.last_move],
            "promoted": [list(square) for square in self.promoted],
            "check": sorted(self.check),
            "game_over": self.game_over,
            "result": self.result,
            "winner": self.winner,
            "last_mover": self.last_mover,
            "halfmove_laps": self.halfmove_laps,
            "auto_queen": bool(self.auto_queen),
            "points_enabled": bool(self.points_enabled),
            "castling_enabled": bool(self.castling_enabled),
            "double_pawn": bool(self.double_pawn),
            "en_passant_enabled": bool(self.en_passant_enabled),
        }

    def load_state(self, state):
        variant = state.get("variant", "classic_cross_14")
        if variant not in FOUR_VARIANTS:
            variant = "classic_cross_14"
        self.variant = variant
        info = FOUR_VARIANTS[variant]
        self.rows = int(info["rows"])
        self.cols = int(info["cols"])
        self.size = int(info["size"])
        self.playable = set(info["playable"])
        self.seats = list(info["seats"])
        self.seat_map = {seat["color"]: seat for seat in self.seats}
        self.colors = [seat["color"] for seat in self.seats]
        self.board = [list(row) for row in state["board"]]
        self.active = list(state["active"])
        self.eliminated = [tuple(item) for item in
                           state.get("eliminated") or []]
        self.turn_index = int(state.get("turn_index", 0))
        self.points = {
            color: int((state.get("points") or {}).get(color, 0))
            for color in self.colors
        }
        stored_castling = state.get("castling") or {}
        self.castling = {}
        for color in self.colors:
            sides = set(stored_castling.get(color) or [])
            if not self.seat_map[color]["castling"]:
                sides = set()
            self.castling[color] = sides & {"L", "R"}
        ep = state.get("en_passant")
        self.en_passant = tuple(ep) if ep else None
        ep_cap = state.get("en_passant_capture")
        self.en_passant_capture = tuple(ep_cap) if ep_cap else None
        self.last_move = {tuple(square) for square in
                          state.get("last_move") or []}
        self.promoted = {tuple(square) for square in
                         state.get("promoted") or []}
        self.check = set(state.get("check") or [])
        self.game_over = bool(state.get("game_over"))
        self.result = state.get("result")
        self.winner = state.get("winner")
        self.last_mover = state.get("last_mover")
        self.halfmove_laps = int(state.get("halfmove_laps", 0))
        self.auto_queen = bool(state.get("auto_queen", True))
        self.points_enabled = bool(state.get("points_enabled", True))
        self.castling_enabled = bool(state.get("castling_enabled", True))
        self.double_pawn = bool(state.get("double_pawn", True))
        self.en_passant_enabled = bool(state.get("en_passant_enabled", True))


# ============================================================
# UI WIDGETS
# ============================================================

class RoundedButton(tk.Canvas):
    def __init__(self, parent, text, command, width, height, bg,
                 fill, hover, fg, font=None, radius=12,
                 disabled_fill="#2a2825", disabled_fg="#6b6761",
                 border=None):
        super().__init__(parent, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        self._text = text
        self._command = command
        self._btn_w = width
        self._btn_h = height
        self._radius = radius
        self._fill = fill
        self._hover = hover
        self._fg = fg
        self._border = border
        self._disabled_fill = disabled_fill
        self._disabled_fg = disabled_fg
        self._font = font or ui_font(13, True)
        self._enabled = True
        self._hovering = False
        self._draw()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.configure(cursor="hand2")

    def _draw(self):
        self.delete("all")
        if not self._enabled:
            fill, fg = self._disabled_fill, self._disabled_fg
        else:
            fill, fg = (self._hover if self._hovering else self._fill), self._fg
        outline = self._border or fill
        round_rect(self, 1, 1, self._btn_w - 1, self._btn_h - 1, self._radius,
                   fill=fill, outline=outline, width=1)
        self.create_text(self._btn_w / 2, self._btn_h / 2, text=self._text,
                         fill=fg, font=self._font)

    def _on_enter(self, _event):
        if self._enabled:
            self._hovering = True
            self._draw()

    def _on_leave(self, _event):
        if self._hovering:
            self._hovering = False
            self._draw()

    def _on_click(self, _event):
        if self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if self._enabled else "")
        self._draw()

    def set_text(self, text):
        self._text = text
        self._draw()

    def set_colors(self, fill, hover, fg):
        self._fill = fill
        self._hover = hover
        self._fg = fg
        self._draw()

    def set_disabled_colors(self, fill, fg):
        self._disabled_fill = fill
        self._disabled_fg = fg
        self._draw()


class Toggle(tk.Canvas):
    def __init__(self, parent, value, command, bg, scale=1.0):
        self._scale = float(scale)
        self._width = max(36, int(round(44 * self._scale)))
        self._height = max(20, int(round(24 * self._scale)))
        super().__init__(parent, width=self._width, height=self._height, bg=bg,
                         highlightthickness=0, bd=0)
        self._value = bool(value)
        self._command = command
        self._draw()
        self.configure(cursor="hand2")
        self.bind("<Button-1>", self._toggle)

    def _draw(self):
        self.delete("all")
        fill = GREEN if self._value else "#3a3733"
        round_rect(self, 0, 0, self._width - 1, self._height - 1,
                   self._height // 2, fill=fill, outline="")
        margin = max(2, int(round(3 * self._scale)))
        radius = max(5, (self._height - 2 * margin) // 2)
        x = (self._width - margin - radius if self._value
             else margin + radius)
        cy = self._height / 2
        self.create_oval(x - radius, cy - radius, x + radius, cy + radius,
                         fill="#ffffff", outline="")

    def _toggle(self, _event=None):
        self._value = not self._value
        self._draw()
        if self._command:
            self._command(self._value)

    def set_value(self, value):
        self._value = bool(value)
        self._draw()


class Stepper(tk.Frame):
    def __init__(self, parent, value, minimum, maximum, step, suffix,
                 command, bg, scale=1.0):
        super().__init__(parent, bg=bg)
        self._value = int(value)
        self._minimum = minimum
        self._maximum = maximum
        self._step = step
        self._suffix = suffix
        self._command = command
        self._bg = bg
        self._scale = float(scale)
        button = max(22, int(round(26 * self._scale)))
        padding = max(2, int(round(4 * self._scale)))

        self._minus = RoundedButton(
            self, "-", lambda: self._change(-self._step),
            width=button, height=button, bg=bg,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(max(11, int(round(14 * self._scale))), True),
            radius=max(5, int(round(8 * self._scale))),
        )
        self._minus.pack(side="left")

        self._label = tk.Label(
            self, text=self._text(), bg=bg, fg=TEXT,
            font=ui_font(max(10, int(round(12 * self._scale))), True),
            width=5, anchor="center",
        )
        self._label.pack(side="left", padx=padding)

        self._plus = RoundedButton(
            self, "+", lambda: self._change(self._step),
            width=button, height=button, bg=bg,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(max(11, int(round(14 * self._scale))), True),
            radius=max(5, int(round(8 * self._scale))),
        )
        self._plus.pack(side="left")

    def _text(self):
        return f"{self._value}{self._suffix}"

    def _change(self, delta):
        self._value = max(self._minimum, min(self._maximum, self._value + delta))
        self._label.configure(text=self._text())
        if self._command:
            self._command(self._value)


# ============================================================
# UPGRADER OVERLAY
# ============================================================

class UpgraderOverlay:
    def __init__(self, app):
        self.app = app
        self.game = app.game
        self.settings = app.settings
        self.color = app.game.turn
        self.k = self._overlay_scale(app)

        self.frame = tk.Frame(app.root, bg=UP_BG)
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.frame.lift()

        self.deposit = None
        self.target = app.last_upgrade_target if app.last_upgrade_target in CHANCE_KEYS else "Q"
        self.spinning = False
        self.applied = False
        self.success = None
        self.landed = False
        self.angle = 0.0
        self._spin_after = None
        self._spin_start = 0.0
        self._spin_duration = 2.6
        self._spin_final = 0.0
        self._spin_chance = 0.0
        self._deposit_options = []
        self._deposit_rects = []
        self._target_rects = []
        self._hover_deposit = None
        self._hover_target = None

        self._collect_options()
        self._preselect()
        self._build()
        self._draw_left_card()
        self._draw_right_card()
        self._draw_wheel(0.0)
        self._update_controls()

    # ---------- layout ----------

    @staticmethod
    def _overlay_scale(app):
        """Scale the upgrader with the main UI so it is not tiny on desktop."""
        app_scale = float(getattr(app, "S", 1.0))
        screen_w = max(1, app.root.winfo_screenwidth())
        screen_h = max(1, app.root.winfo_screenheight())
        return max(1.0, min(app_scale, 1.35,
                            (screen_h - 40) / 700.0,
                            (screen_w - 40) / 820.0))

    def _f(self, size, bold=False):
        return ui_font(max(1, int(round(size * self.k))), bold)

    def _q(self, value):
        return value * self.k

    def _build(self):
        content = tk.Frame(self.frame, bg=UP_BG)
        content.place(relx=0.5, rely=0.5, anchor="center",
                      width=int(round(820 * self.k)),
                      height=int(round(700 * self.k)))

        header = tk.Frame(content, bg=UP_BG,
                          height=int(round(44 * self.k)))
        header.pack(fill="x")
        header.pack_propagate(False)

        center = tk.Frame(header, bg=UP_BG)
        center.place(relx=0.5, rely=0.5, anchor="center")
        logo_size = max(20, int(round(30 * self.k)))
        logo = tk.Canvas(center, width=logo_size, height=logo_size, bg=UP_BG,
                         highlightthickness=0, bd=0)
        logo.pack(side="left")
        draw_chevrons(logo, logo_size / 2, logo_size / 2,
                      max(4, 10 * self.k), max(3, 8 * self.k),
                      max(1, int(round(5 * self.k))), YELLOW, ORANGE)
        tk.Label(center, text="UPGRADER", bg=UP_BG, fg=UP_TEXT,
                 font=self._f(17, True)).pack(
            side="left", padx=(int(round(8 * self.k)), 0))

        close_size = max(24, int(round(36 * self.k)))
        self.close_btn = RoundedButton(
            header, "×", self.close, width=close_size, height=close_size,
            bg=UP_BG, fill="#1b1b1b", hover="#2c2c2c", fg="#cfccc6",
            font=self._f(18), radius=max(6, int(round(10 * self.k))),
        )
        self.close_btn.place(relx=1.0, rely=0.5, anchor="e")

        wheel_size = max(180, int(round(240 * self.k)))
        self.wheel = tk.Canvas(content, width=wheel_size,
                               height=wheel_size, bg=UP_BG,
                               highlightthickness=0, bd=0)
        self.wheel.pack(pady=(int(round(4 * self.k)), 0))

        self.result_var = tk.StringVar(value="")
        self.result_label = tk.Label(
            content, textvariable=self.result_var, bg=UP_BG,
            fg=UP_MUTED, font=self._f(12, True),
        )
        self.result_label.pack(pady=(int(round(2 * self.k)),
                                     int(round(4 * self.k))))

        cards = tk.Frame(content, bg=UP_BG)
        cards.pack(fill="x", padx=int(round(24 * self.k)))
        card_w = max(240, int(round(378 * self.k)))
        card_h = max(180, int(round(280 * self.k)))
        self.left_card = tk.Canvas(cards, width=card_w, height=card_h,
                                   bg=UP_BG, highlightthickness=0, bd=0)
        self.left_card.pack(side="left")
        tk.Frame(cards, bg=UP_BG, width=max(6, int(round(16 * self.k))),
                 height=1).pack(side="left")
        self.right_card = tk.Canvas(cards, width=card_w, height=card_h,
                                    bg=UP_BG, highlightthickness=0, bd=0)
        self.right_card.pack(side="left")

        self.improve_btn = RoundedButton(
            content, "УЛУЧШИТЬ", self._on_improve,
            width=max(400, int(round(772 * self.k))),
            height=max(36, int(round(54 * self.k))),
            bg=UP_BG, fill=YELLOW, hover=YELLOW_HOVER,
            fg="#151300", font=self._f(15, True),
            radius=max(6, int(round(12 * self.k))),
            disabled_fill="#242218", disabled_fg="#6f6954",
        )
        self.improve_btn.pack(padx=int(round(24 * self.k)),
                              pady=(int(round(12 * self.k)), 0))

        tk.Label(
            content,
            text="Ставка сгорает при провале. Апгрейдер тратит ход.",
            bg=UP_BG, fg="#6e6a63", font=self._f(9),
        ).pack(pady=(int(round(8 * self.k)), 0))

        self.left_card.bind("<Button-1>", self._on_left_click)
        self.left_card.bind("<Motion>", self._on_left_motion)
        self.left_card.bind("<Leave>", self._on_left_leave)
        self.right_card.bind("<Button-1>", self._on_right_click)
        self.right_card.bind("<Motion>", self._on_right_motion)
        self.right_card.bind("<Leave>", self._on_right_leave)

    def _collect_options(self):
        self._deposit_options = []
        for r in range(8):
            for c in range(8):
                piece = self.game.board[r][c]
                if side_of(piece) == self.color and piece.upper() != "K":
                    self._deposit_options.append(
                        (r, c, piece, self.game.can_remove(r, c))
                    )

    def _preselect(self):
        candidates = []
        if self.app.selected is not None:
            candidates.append(self.app.selected)
        if self.app.last_upgrade_deposit is not None:
            candidates.append(self.app.last_upgrade_deposit)

        for square in candidates:
            for r, c, piece, allowed in self._deposit_options:
                if (r, c) == square and allowed:
                    self.deposit = (r, c)
                    break
            if self.deposit:
                break

        if self.deposit and self.target == "P" and self.deposit[0] in (0, 7):
            self.target = "Q"
        self._ensure_target()

    # ---------- cards ----------

    def _deposit_display_piece(self):
        if not self.deposit:
            return None
        for r, c, piece, _allowed in self._deposit_options:
            if (r, c) == self.deposit:
                return piece
        r, c = self.deposit
        piece = self.game.board[r][c]
        return piece if piece != "." else None

    def _deposit_kind(self):
        piece = self._deposit_display_piece()
        return piece.upper() if piece else None

    def _target_allowed(self, kind):
        if kind not in CHANCE_KEYS:
            return False
        if kind == "P" and self.deposit and self.deposit[0] in (0, 7):
            return False
        # No point in "upgrading" a knight into another knight.
        return not (self.deposit and self._deposit_kind() == kind)

    def _fallback_target(self):
        deposit_kind = self._deposit_kind()
        for kind in ("Q", "R", "B", "N"):
            if kind != deposit_kind:
                return kind
        return "Q"

    def _ensure_target(self):
        if self.deposit and not self._target_allowed(self.target):
            self.target = self._fallback_target()

    def _draw_left_card(self):
        c = self.left_card
        c.delete("all")
        round_rect(c, 1, 1, 377, 279, 14, fill=UP_CARD,
                   outline=UP_BORDER, width=1)
        c.create_text(18, 16, text="ТВОЯ СТАВКА", anchor="nw",
                      fill=UP_MUTED, font=self._f(9, True))

        display_piece = self._deposit_display_piece()
        if self.deposit and display_piece:
            r, cc = self.deposit
            if self.landed and not self.success:
                glow = ((46, "#350b08"), (37, "#4a0e0b"), (28, "#5e120e"))
            elif self.landed and self.success:
                glow = ((46, "#193000"), (37, "#224000"), (28, "#2c5200"))
            else:
                glow = ((46, "#2b2400"), (37, "#3a3000"), (28, "#4c3f00"))
            for radius, color in glow:
                c.create_oval(66 - radius, 98 - radius, 66 + radius, 98 + radius,
                              fill=color, outline="")
            self.app.skin.draw(c, 66, 98, display_piece,
                               max(16, int(round(66 * self.k))))
            c.create_text(66, 152, text=PIECE_NAMES[display_piece.upper()],
                          fill=UP_TEXT, font=self._f(12, True))
            c.create_text(66, 170, text=square_name(r, cc),
                          fill=UP_MUTED, font=self._f(10, True))
        else:
            c.create_oval(32, 64, 100, 132, outline=UP_BORDER, width=2,
                          dash=(4, 4))
            c.create_text(66, 97, text="?", fill="#56524c",
                          font=self._f(28, True))
            c.create_text(66, 152, text="Не выбрана", fill=UP_MUTED,
                          font=self._f(11, True))
            c.create_text(66, 170, text="нажми на фигуру", fill=UP_DIM,
                          font=self._f(9))

        x0, y0 = 138, 54
        tile_w, tile_h, gap = 42, 42, 4
        self._deposit_rects = []
        for i, (r, cc, piece, allowed) in enumerate(self._deposit_options):
            row, col = divmod(i, 5)
            x = x0 + col * (tile_w + gap)
            y = y0 + row * (tile_h + gap)
            self._deposit_rects.append((x * self.k, y * self.k,
                                        (x + tile_w) * self.k,
                                        (y + tile_h) * self.k))

            chosen = self.deposit == (r, cc)
            hovered = self._hover_deposit == i and allowed and not self.spinning and not self.applied
            if not allowed:
                fill, outline = "#111111", "#1d1d1d"
                coord_color = "#3d3a35"
            elif chosen:
                if self.landed and not self.success:
                    fill, outline = "#2a0d0b", UP_RED
                elif self.landed and self.success:
                    fill, outline = "#14240c", GREEN
                else:
                    fill, outline = "#2a2405", YELLOW
                coord_color = "#d7c45c"
            elif hovered:
                fill, outline = "#202020", "#4a4a4a"
                coord_color = UP_MUTED
            else:
                fill, outline = "#1b1b1b", "#262626"
                coord_color = UP_MUTED

            round_rect(c, x, y, x + tile_w, y + tile_h, 7,
                       fill=fill, outline=outline, width=2 if chosen else 1)
            piece_size = max(8, int(round(27 * self.k)))
            if not allowed:
                self.app.skin.draw(c, x + tile_w / 2, y + 17, piece,
                                   piece_size, dim=True)
            else:
                self.app.skin.draw(c, x + tile_w / 2, y + 17, piece,
                                   piece_size)
            c.create_text(x + tile_w / 2, y + 33,
                          text=square_name(r, cc), fill=coord_color,
                          font=self._f(8, True))

        if any(not allowed for _, _, _, allowed in self._deposit_options):
            c.create_text(18, 258, anchor="w",
                          text="Серые фигуры прикрывают короля",
                          fill="#625e57", font=self._f(8))
        c.scale("all", 0, 0, self.k, self.k)

    def _display_chance(self, kind):
        base = max(0, min(100, int(self.settings.chances.get(kind, 0))))
        if not self.deposit:
            return base
        if not self._target_allowed(kind):
            return 0
        r, c = self.deposit
        piece = self.game.board[r][c]
        if piece == ".":
            return base
        return upgrade_chance_percent(piece, kind, self.settings.chances)

    def _draw_right_card(self):
        c = self.right_card
        c.delete("all")
        round_rect(c, 1, 1, 377, 279, 14, fill=UP_CARD,
                   outline=UP_BORDER, width=1)
        c.create_text(18, 16, text="ЧТО ПОЛУЧИШЬ", anchor="nw",
                      fill=UP_MUTED, font=self._f(9, True))

        for radius, color in ((46, "#2b2400"), (37, "#3a3000"), (28, "#4c3f00")):
            c.create_oval(66 - radius, 96 - radius, 66 + radius, 96 + radius,
                          fill=color, outline="")

        preview_piece = self.target if self.color == "w" else self.target.lower()
        self.app.skin.draw(c, 66, 96, preview_piece,
                           max(16, int(round(66 * self.k))))

        chance = self._display_chance(self.target)
        c.create_text(132, 72, anchor="w", text=PIECE_NAMES[self.target],
                      fill=UP_TEXT, font=self._f(17, True))
        c.create_text(132, 100, anchor="w",
                      text="ШАНС" if self.deposit else "БАЗА",
                      fill=UP_MUTED, font=self._f(9, True))
        c.create_text(132, 124, anchor="w",
                      text=f"{chance}%",
                      fill=YELLOW, font=self._f(27, True))

        x0, y0 = 18, 164
        tile_w, tile_h, gap = 62, 62, 8
        self._target_rects = []
        for i, kind in enumerate(CHANCE_KEYS):
            x = x0 + i * (tile_w + gap)
            y = y0
            self._target_rects.append((x * self.k, y * self.k,
                                       (x + tile_w) * self.k,
                                       (y + tile_h) * self.k))
            chosen = self.target == kind
            allowed = self._target_allowed(kind)
            same_kind = bool(self.deposit and self._deposit_kind() == kind)
            hovered = self._hover_target == i and allowed and not self.spinning and not self.applied

            if chosen:
                fill, outline = "#2a2405", YELLOW
            elif hovered:
                fill, outline = "#202020", "#4a4a4a"
            elif not allowed:
                fill, outline = "#111111", "#1d1d1d"
            else:
                fill, outline = "#1b1b1b", "#262626"

            round_rect(c, x, y, x + tile_w, y + tile_h, 8,
                       fill=fill, outline=outline, width=2 if chosen else 1)

            glyph = kind if self.color == "w" else kind.lower()
            piece_size = max(8, int(round(32 * self.k)))
            if allowed:
                self.app.skin.draw(c, x + tile_w / 2, y + 24, glyph,
                                   piece_size)
            else:
                self.app.skin.draw(c, x + tile_w / 2, y + 24, glyph,
                                   piece_size, dim=True)
            tile_chance = self._display_chance(kind)
            tile_text = "ТА ЖЕ" if same_kind else f"{tile_chance}%"
            c.create_text(x + tile_w / 2, y + 48,
                          text=tile_text,
                          fill=YELLOW if chosen else (UP_MUTED if allowed else "#47433d"),
                          font=self._f(8 if same_kind else 9, True))

        c.create_text(18, 252, anchor="w",
                      text="Шанс зависит от ставки · ту же фигуру выбрать нельзя",
                      fill="#625e57", font=self._f(8))
        c.scale("all", 0, 0, self.k, self.k)

    # ---------- wheel ----------

    def _draw_wheel(self, angle):
        c = self.wheel
        c.delete("all")
        cx, cy, radius = 120, 112, 92
        chance = max(0, min(100, self._display_chance(self.target))) / 100.0
        span = chance * 360.0

        c.create_oval(cx - radius - 6, cy - radius - 6,
                      cx + radius + 6, cy + radius + 6,
                      fill="#050505", outline="")
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                      fill="#141414", outline="#262626", width=2)

        if span >= 359.999:
            c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                          fill=YELLOW, outline="")
        else:
            if span > 0:
                c.create_arc(cx - radius, cy - radius, cx + radius, cy + radius,
                             start=angle, extent=span, fill=YELLOW, outline="")
            if span < 359.999:
                c.create_arc(cx - radius, cy - radius, cx + radius, cy + radius,
                             start=angle + span, extent=360.0 - span,
                             fill="#1a1a1a", outline="")

        # Rim ticks
        for i in range(60):
            theta = math.radians(angle + i * 6)
            outer = radius - 3
            inner = radius - (8 if i % 5 == 0 else 5)
            x1 = cx + math.cos(theta) * inner
            y1 = cy - math.sin(theta) * inner
            x2 = cx + math.cos(theta) * outer
            y2 = cy - math.sin(theta) * outer
            c.create_line(x1, y1, x2, y2, fill="#3c3c3c", width=1)

        # Radial separators at the sector edges
        if 0 < span < 359.999:
            for edge in (angle, angle + span):
                theta = math.radians(edge)
                c.create_line(cx + math.cos(theta) * 52, cy - math.sin(theta) * 52,
                              cx + math.cos(theta) * radius, cy - math.sin(theta) * radius,
                              fill="#0b0b0b", width=2)

        # Glow rim
        c.create_arc(cx - radius - 2, cy - radius - 2,
                     cx + radius + 2, cy + radius + 2,
                     start=205, extent=130, style="arc",
                     outline="#7a4a00", width=3)

        # Hub + logo
        c.create_oval(cx - 58, cy - 58, cx + 58, cy + 58,
                      fill="#090909", outline="#252525", width=1)
        c.create_oval(cx - 52, cy - 52, cx + 52, cy + 52,
                      fill="#090909", outline="#171717", width=1)
        draw_chevrons(c, cx, cy - 1, 27, 17, 11, YELLOW, "#eaa900")

        if self.landed:
            rim = GREEN if self.success else UP_RED
            c.create_oval(cx - radius - 3, cy - radius - 3,
                          cx + radius + 3, cy + radius + 3,
                          outline=rim, width=2)

        # Pointer
        tip = cy + radius + 2
        c.create_polygon(cx - 11, tip + 24, cx + 11, tip + 24, cx, tip,
                         fill=YELLOW if not self.landed else (GREEN if self.success else UP_RED),
                         outline="#050505", width=1)
        c.create_line(cx - 14, tip + 26, cx + 14, tip + 26,
                      fill="#2a2a2a", width=2)
        c.scale("all", 0, 0, self.k, self.k)

    # ---------- interaction ----------

    def _locked(self):
        return self.spinning or self.applied

    def set_deposit(self, r, c):
        if self._locked():
            return
        for rr, cc, piece, allowed in self._deposit_options:
            if (rr, cc) == (r, c) and allowed:
                self.deposit = (r, c)
                if self.target == "P" and r in (0, 7):
                    self.target = "Q"
                self._ensure_target()
                self._draw_left_card()
                self._draw_right_card()
                self._draw_wheel(self.angle)
                self._update_controls()
                return

    def set_target(self, kind):
        if self._locked():
            return
        if not self._target_allowed(kind):
            return
        self.target = kind
        self._draw_right_card()
        self._draw_wheel(self.angle)
        self._update_controls()

    def _on_left_click(self, event):
        if self._locked():
            return
        for i, (x1, y1, x2, y2) in enumerate(self._deposit_rects):
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                if i < len(self._deposit_options):
                    r, c, _, allowed = self._deposit_options[i]
                    if allowed:
                        self.set_deposit(r, c)
                return

    def _on_right_click(self, event):
        if self._locked():
            return
        for i, (x1, y1, x2, y2) in enumerate(self._target_rects):
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                if i < len(CHANCE_KEYS):
                    kind = CHANCE_KEYS[i]
                    if not self._target_allowed(kind):
                        return
                    self.set_target(kind)
                return

    def _hover_index(self, event, rects):
        for i, (x1, y1, x2, y2) in enumerate(rects):
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                return i
        return None

    def _on_left_motion(self, event):
        idx = self._hover_index(event, self._deposit_rects)
        allowed = (idx is not None and idx < len(self._deposit_options)
                   and self._deposit_options[idx][3]
                   and not self._locked())
        self.left_card.configure(cursor="hand2" if allowed else "")
        if idx != self._hover_deposit:
            self._hover_deposit = idx
            self._draw_left_card()

    def _on_left_leave(self, _event):
        self.left_card.configure(cursor="")
        if self._hover_deposit is not None:
            self._hover_deposit = None
            self._draw_left_card()

    def _on_right_motion(self, event):
        idx = self._hover_index(event, self._target_rects)
        allowed = idx is not None and not self._locked()
        if allowed and idx < len(CHANCE_KEYS) \
                and not self._target_allowed(CHANCE_KEYS[idx]):
            allowed = False
        self.right_card.configure(cursor="hand2" if allowed else "")
        if idx != self._hover_target:
            self._hover_target = idx
            self._draw_right_card()

    def _on_right_leave(self, _event):
        self.right_card.configure(cursor="")
        if self._hover_target is not None:
            self._hover_target = None
            self._draw_right_card()

    # ---------- spin ----------

    def _update_controls(self):
        if self.applied:
            return
        if self.spinning:
            return
        ready = bool(self.deposit and self.target
                     and self._target_allowed(self.target))
        self.improve_btn.set_enabled(ready)
        self.improve_btn.set_text("УЛУЧШИТЬ")
        if ready:
            self.result_var.set(
                f"Шанс успеха: {self._display_chance(self.target)}%"
            )
            self.result_label.configure(fg=UP_MUTED)
        elif self.deposit and self.target:
            self.result_var.set("Эту цель нельзя выбрать — выбери другую")
            self.result_label.configure(fg=UP_RED)
        elif self.target:
            self.result_var.set(
                f"База цели: {self._display_chance(self.target)}%. "
                f"Выбери ставку."
            )
            self.result_label.configure(fg=UP_MUTED)
        else:
            self.result_var.set("Выбери ставку и цель")
            self.result_label.configure(fg=UP_MUTED)

    def _on_improve(self):
        if self.applied:
            self.close()
            return
        if self.spinning:
            return
        if not self.deposit or not self.target or not self._target_allowed(self.target):
            return
        self.spin()

    def spin(self):
        if self.spinning or self.applied or not self.deposit or not self.target:
            return
        if not self._target_allowed(self.target):
            return

        chance = max(0, min(100, self._display_chance(self.target))) / 100.0
        span = chance * 360.0
        if chance <= 0:
            success = False
        elif chance >= 1:
            success = True
        else:
            success = random.random() < chance

        if success:
            margin = min(8.0, max(0.5, span * 0.12))
            rel = random.uniform(margin, max(margin, span - margin))
        else:
            fail_span = 360.0 - span
            margin = min(8.0, max(0.5, fail_span * 0.12))
            rel = span + random.uniform(margin, max(margin, fail_span - margin))
            rel %= 360.0

        target_angle = (270.0 - rel) % 360.0
        self._spin_final = 5 * 360.0 + target_angle
        self._spin_chance = chance
        self.success = success
        self.landed = False
        self.spinning = True
        self._spin_start = time.monotonic()
        self.left_card.configure(cursor="")
        self.right_card.configure(cursor="")
        self.improve_btn.set_enabled(False)
        self.close_btn.set_enabled(False)
        self.result_var.set("Крутим...")
        self.result_label.configure(fg=UP_MUTED)
        self._draw_left_card()
        self._draw_right_card()
        self._animate_spin()

    def _animate_spin(self):
        if not self.frame.winfo_exists():
            return
        elapsed = time.monotonic() - self._spin_start
        t = min(1.0, elapsed / self._spin_duration)
        eased = 1.0 - (1.0 - t) ** 3
        self.angle = self._spin_final * eased
        self._draw_wheel(self.angle)
        if t < 1.0:
            self._spin_after = self.app.root.after(16, self._animate_spin)
        else:
            self.angle = self._spin_final
            self._draw_wheel(self.angle)
            self._finish_spin()

    def _finish_spin(self):
        self._spin_after = None
        self.spinning = False
        self.landed = True
        r, c = self.deposit
        ok = self.game.do_upgrade(
            r, c, self.target, self.success,
            cooldown=self.settings.cooldown,
        )
        if not ok:
            self.result_var.set("Фигура больше недоступна")
            self.result_label.configure(fg=UP_RED)
            self.success = None
            self.landed = False
            self.improve_btn.set_enabled(True)
            self.close_btn.set_enabled(True)
            self._draw_wheel(0.0)
            return

        self.applied = True
        self.app.last_upgrade_deposit = (r, c)
        self.app.last_upgrade_target = self.target
        self.app.refresh()
        self.app.broadcast_network_state(
            self.game.to_state(),
            {"color": self.color, "upgrade": bool(self.success),
             "target": self.target},
        )

        if self.success:
            self.result_var.set(
                f"УСПЕХ! Получена фигура: {PIECE_NAMES[self.target]}"
            )
            self.result_label.configure(fg=YELLOW)
        else:
            self.result_var.set("ПРОВАЛ. Ставка уничтожена")
            self.result_label.configure(fg=UP_RED)

        self.improve_btn.set_text("ЗАБРАТЬ")
        self.improve_btn.set_enabled(True)
        self.close_btn.set_enabled(True)
        self._draw_left_card()
        self._draw_right_card()
        self._draw_wheel(self.angle)

    # ---------- closing ----------

    def close(self):
        if self.spinning:
            return
        if self._spin_after is not None:
            try:
                self.app.root.after_cancel(self._spin_after)
            except tk.TclError:
                pass
            self._spin_after = None
        applied, success, deposit = self.applied, self.success, self.deposit
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
        self.app.on_upgrader_closed(applied, success, deposit)

    def force_close(self):
        if self._spin_after:
            try:
                self.app.root.after_cancel(self._spin_after)
            except tk.TclError:
                pass
            self._spin_after = None
        try:
            self.frame.destroy()
        except tk.TclError:
            pass


# ============================================================
# SETTINGS OVERLAY
# ============================================================

class SettingsOverlay:
    def __init__(self, app):
        self.app = app
        self.settings = app.settings
        self.k = self._modal_scale()
        self.frame = tk.Frame(app.root, bg="#0d0d0c")
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.frame.lift()
        self.card = tk.Frame(self.frame, bg=PANEL,
                             highlightbackground=BORDER, highlightthickness=1)
        self.card.place(relx=0.5, rely=0.5, anchor="center",
                        width=self._k(660), height=self._k(740))
        self._build_card()

    def _modal_scale(self):
        """Keep the fixed-size settings card as readable as the main UI."""
        app_scale = float(getattr(self.app, "S", 1.0))
        screen_w = max(1, self.app.root.winfo_screenwidth())
        screen_h = max(1, self.app.root.winfo_screenheight())
        win_w = max(1, self.app.root.winfo_width())
        win_h = max(1, self.app.root.winfo_height())
        available_w = min(screen_w, win_w)
        available_h = min(screen_h, win_h)
        limit = min((available_h - 24) / 740.0,
                    (available_w - 24) / 660.0)
        return max(1.0, min(max(1.0, app_scale), 1.55, limit))

    def _k(self, value):
        return max(1, int(round(value * self.k)))

    def _f(self, size, bold=False):
        return ui_font(max(1, int(round(size * self.k))), bold)

    def relayout(self):
        """Shrink/grow the card when the window or UI scale changes."""
        try:
            if not self.card.winfo_exists():
                return
        except tk.TclError:
            return
        new_scale = self._modal_scale()
        if abs(new_scale - self.k) < 0.002:
            return
        self.k = new_scale
        self.card.place_configure(width=self._k(660), height=self._k(740))
        self._build_card()

    def _build_card(self):
        for child in self.card.winfo_children():
            child.destroy()

        header = tk.Frame(self.card, bg=PANEL, height=self._k(70))
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="НАСТРОЙКИ", bg=PANEL, fg=TEXT,
                 font=self._f(20, True)).pack(side="left",
                                               padx=self._k(24))
        tk.Label(header, text="Шансы и правила режима", bg=PANEL, fg=MUTED,
                 font=self._f(11)).pack(side="left",
                                         padx=(self._k(10), 0),
                                         pady=(self._k(4), 0))
        self.close_btn = RoundedButton(
            header, "×", self.close, width=self._k(34), height=self._k(34),
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=self._f(20), radius=self._k(9),
        )
        self.close_btn.pack(side="right", padx=self._k(20))
        tk.Frame(self.card, bg=BORDER, height=max(1, self._k(1))).pack(fill="x")

        body = tk.Frame(self.card, bg=PANEL)
        body.pack(fill="both", expand=True, padx=self._k(24))

        self._section(body, "ИГРА", "Включай механики и подсказки.")
        self._toggle_row(body, "Режим Upgrader", self.settings.upgrader_enabled,
                         self._set_upgrader)
        self._toggle_row(body, "Тайм-стоп (2 игрока)",
                         self.settings.time_stop_enabled,
                         self._set_time_stop)
        self._toggle_row(body, "Неудачные взятия", self.settings.failed_capture_enabled,
                         self._set_failed_capture)
        self._toggle_row(body, "Подсказки ходов", self.settings.show_hints,
                         self._set_hints)
        self._toggle_row(body, "Координаты на доске", self.settings.show_coords,
                         self._set_coords)

        sound_row = tk.Frame(body, bg=PANEL, height=self._k(30))
        sound_row.pack(fill="x")
        sound_row.pack_propagate(False)
        tk.Label(sound_row, text="Звуки", bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left")
        Toggle(sound_row, self.settings.sound_enabled, self._set_sound,
               PANEL, scale=self.k * 0.86).pack(
            side="left", padx=(self._k(8), 0))
        self.sound_pack_btn = RoundedButton(
            sound_row, "", self._cycle_sound_pack,
            width=self._k(160), height=self._k(25), bg=PANEL,
            fill="#33312d", hover="#45423e", fg=MUTED,
            font=self._f(10, True), radius=self._k(7),
        )
        self.sound_pack_btn.pack(side="right")

        anim_row = tk.Frame(body, bg=PANEL, height=self._k(30))
        anim_row.pack(fill="x")
        anim_row.pack_propagate(False)
        tk.Label(anim_row, text="Анимации", bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left")
        Toggle(anim_row, self.settings.animations_enabled,
               self._set_animations, PANEL,
               scale=self.k * 0.86).pack(
            side="left", padx=(self._k(8), 0))
        self.anim_pack_btn = RoundedButton(
            anim_row, "", self._cycle_animation_pack,
            width=self._k(160), height=self._k(25), bg=PANEL,
            fill="#33312d", hover="#45423e", fg=MUTED,
            font=self._f(10, True), radius=self._k(7),
        )
        self.anim_pack_btn.pack(side="right")
        self._update_pack_buttons()

        scale_row = tk.Frame(body, bg=PANEL)
        scale_row.pack(fill="x", pady=(self._k(4), 0))
        tk.Label(scale_row, text="Масштаб интерфейса", bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left")
        self.scale_stepper = Stepper(
            scale_row, self.settings.ui_scale, MIN_UI_ZOOM, MAX_UI_ZOOM,
            5, "%", self._set_ui_scale, PANEL, scale=self.k,
        )
        self.scale_stepper.pack(side="right")
        tk.Label(body, text="100% — заполнить окно; меньше — компактнее.",
                 bg=PANEL, fg=DIM, font=self._f(10)).pack(
            anchor="w", pady=(0, self._k(2)))

        self._section(body, "ШАНСЫ АПГРЕЙДА",
                      "Базовый шанс цели; фактический зависит от ставки.")
        for kind in CHANCE_KEYS:
            self._chance_row(body, kind)

        self._section(body, "РИСК", "Провал взятия и перезарядка.")
        self._risk_row(body, "Провал взятия", self.settings.failed_capture_chance,
                       0, 100, 5, "%", self._set_failed_chance)
        self._risk_row(body, "Перезарядка, ходов", self.settings.cooldown,
                       0, 10, 1, "", self._set_cooldown)

        footer = tk.Frame(self.card, bg=PANEL)
        footer.pack(side="bottom", fill="x", padx=self._k(24),
                    pady=(0, self._k(18)))
        tk.Label(footer, text="Изменения применяются сразу.",
                 bg=PANEL, fg=DIM, font=self._f(10)).pack(side="left")
        done = RoundedButton(
            footer, "ГОТОВО", self.close, width=self._k(150),
            height=self._k(42), bg=PANEL,
            fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=self._f(13, True), radius=self._k(10),
        )
        done.pack(side="right")
        reset = RoundedButton(
            footer, "СБРОСИТЬ", self._reset, width=self._k(150),
            height=self._k(42), bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=self._f(13, True), radius=self._k(10),
        )
        reset.pack(side="right", padx=(0, self._k(10)))

    def _section(self, parent, title, subtitle):
        tk.Label(parent, text=title, bg=PANEL, fg=GREEN,
                 font=self._f(11, True)).pack(anchor="w",
                                               pady=(self._k(9), 0))
        tk.Label(parent, text=subtitle, bg=PANEL, fg=DIM,
                 font=self._f(11)).pack(anchor="w",
                                         pady=(0, self._k(3)))

    def _toggle_row(self, parent, text, value, command):
        row = tk.Frame(parent, bg=PANEL, height=self._k(30))
        row.pack(fill="x")
        row.pack_propagate(False)
        tk.Label(row, text=text, bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left")
        toggle = Toggle(row, value, command, bg=PANEL, scale=self.k)
        toggle.pack(side="right")

    def _glyph_label(self, parent, kind):
        frame = tk.Frame(parent, bg=PANEL)
        thumb_size = self._k(22)
        thumb = tk.Canvas(frame, width=thumb_size, height=thumb_size,
                          bg=PANEL, highlightthickness=0, bd=0)
        thumb.pack(side="left")
        self.app.skin.draw(thumb, thumb_size / 2, thumb_size / 2,
                           kind, self._k(21))
        tk.Label(frame, text=PIECE_NAMES[kind], bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left",
                                         padx=(self._k(6), 0))
        return frame

    def _chance_row(self, parent, kind):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=self._k(1))
        self._glyph_label(row, kind).pack(side="left")
        stepper = Stepper(
            row, self.settings.chances[kind], 0, 100, 5, "%",
            lambda value, k=kind: self._set_chance(k, value), PANEL,
            scale=self.k,
        )
        stepper.pack(side="right")

    def _risk_row(self, parent, text, value, minimum, maximum, step,
                  suffix, command):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=self._k(1))
        tk.Label(row, text=text, bg=PANEL, fg=TEXT,
                 font=self._f(13)).pack(side="left")
        stepper = Stepper(
            row, value, minimum, maximum, step, suffix,
            command, PANEL, scale=self.k,
        )
        stepper.pack(side="right")

    # ---- setters ----

    def _set_upgrader(self, value):
        self.settings.upgrader_enabled = value
        self.app.on_settings_changed()

    def _set_time_stop(self, value):
        self.settings.time_stop_enabled = bool(value)
        self.app.on_settings_changed()

    def _set_failed_capture(self, value):
        self.settings.failed_capture_enabled = value
        self.app.on_settings_changed()

    def _set_hints(self, value):
        self.settings.show_hints = value
        self.app.on_settings_changed()

    def _set_coords(self, value):
        self.settings.show_coords = value
        self.app.on_settings_changed()

    def _set_sound(self, value):
        self.settings.sound_enabled = bool(value)
        self.app.on_settings_changed()
        if value:
            self.app.sound.play("notify")

    def _set_animations(self, value):
        self.settings.animations_enabled = bool(value)
        self.app.on_settings_changed()

    SOUND_LABELS = {
        "chesscom": "Chess.com",
        "duolingo": "Duolingo",
        "park": "Chess in the Park",
        "synth": "Синтез",
    }
    ANIM_LABELS = {
        "chesscom": "Chess.com",
        "duolingo": "Duolingo",
        "park": "Chess in the Park",
    }

    def _update_pack_buttons(self):
        if hasattr(self, "sound_pack_btn"):
            label = self.SOUND_LABELS.get(self.settings.sound_pack, "Синтез")
            self.sound_pack_btn.set_text("Пак: " + label)
        if hasattr(self, "anim_pack_btn"):
            label = self.ANIM_LABELS.get(self.settings.animation_pack,
                                         "Chess.com")
            self.anim_pack_btn.set_text("Пак: " + label)

    def _cycle_sound_pack(self):
        keys = ("chesscom", "duolingo", "park", "synth")
        try:
            idx = keys.index(self.settings.sound_pack)
        except ValueError:
            idx = 0
        self.settings.sound_pack = keys[(idx + 1) % len(keys)]
        self._update_pack_buttons()
        self.app.on_settings_changed()
        self.app.sound.play("move")
        if self.settings.sound_pack == "chesscom":
            self.app._download_sound_pack()

    def _cycle_animation_pack(self):
        keys = ("chesscom", "duolingo", "park")
        try:
            idx = keys.index(self.settings.animation_pack)
        except ValueError:
            idx = 0
        self.settings.animation_pack = keys[(idx + 1) % len(keys)]
        self._update_pack_buttons()
        self.app.on_settings_changed()

    def _set_ui_scale(self, value):
        self.settings.ui_scale = value
        self.app.on_settings_changed()

    def _set_chance(self, kind, value):
        self.settings.chances[kind] = value
        self.app.on_settings_changed()

    def _set_failed_chance(self, value):
        self.settings.failed_capture_chance = value
        self.app.on_settings_changed()

    def _set_cooldown(self, value):
        self.settings.cooldown = value
        self.app.on_settings_changed()

    def _reset(self):
        self.settings.reset()
        self._build_card()
        self.app.on_settings_changed()

    def close(self):
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
        self.app.on_settings_closed()

    def force_close(self):
        try:
            self.frame.destroy()
        except tk.TclError:
            pass


# ============================================================
# SKIN IMPORT OVERLAY
# ============================================================

class ImportOverlay:
    def __init__(self, app):
        self.app = app
        self.manager = app.skin_manager
        self._alive = True
        self._busy = False
        self.frame = tk.Frame(app.root, bg="#0d0d0c")
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.frame.lift()
        self.card = tk.Frame(self.frame, bg=PANEL,
                             highlightbackground=BORDER, highlightthickness=1)
        self.card.place(relx=0.5, rely=0.5, anchor="center",
                        width=640, height=440)
        self._buttons = []
        self._build()

    def _build(self):
        header = tk.Frame(self.card, bg=PANEL, height=64)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="ИМПОРТ СКИНА", bg=PANEL, fg=TEXT,
                 font=ui_font(18, True)).pack(side="left", padx=24)
        tk.Label(header, text="набор из 12 PNG-фигур", bg=PANEL, fg=MUTED,
                 font=ui_font(9)).pack(side="left", padx=(8, 0), pady=(4, 0))
        self.close_btn = RoundedButton(
            header, "×", self.close, width=34, height=34, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(18), radius=9,
        )
        self.close_btn.pack(side="right", padx=20)
        tk.Frame(self.card, bg=BORDER, height=1).pack(fill="x")

        body = tk.Frame(self.card, bg=PANEL)
        body.pack(fill="both", expand=True, padx=24, pady=14)

        chess_card = tk.Frame(body, bg="#131313",
                              highlightbackground="#2b2a27",
                              highlightthickness=1)
        chess_card.pack(fill="x")
        chess_inner = tk.Frame(chess_card, bg="#131313")
        chess_inner.pack(fill="x", padx=14, pady=12)
        tk.Label(chess_inner, text="CHESS.COM NEO", bg="#131313", fg=YELLOW,
                 font=ui_font(10, True)).pack(anchor="w")
        tk.Label(
            chess_inner,
            text="Нео-набор фигур. 12 PNG скачиваются один раз и хранятся локально.",
            bg="#131313", fg=MUTED, font=ui_font(9),
            justify="left", anchor="w", wraplength=540,
        ).pack(anchor="w", pady=(3, 8))
        btn = RoundedButton(
            chess_inner, "ЗАГРУЗИТЬ С CHESS.COM", self._import_chesscom,
            width=564, height=40, bg="#131313",
            fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(10, True), radius=9,
        )
        btn.pack()
        self._buttons.append(btn)

        tk.Label(body, text="ИЗ ИНТЕРНЕТА (ZIP)", bg=PANEL, fg=MUTED,
                 font=ui_font(9, True)).pack(anchor="w", pady=(14, 4))
        url_row = tk.Frame(body, bg=PANEL)
        url_row.pack(fill="x")
        self.url_var = tk.StringVar(value="")
        entry = tk.Entry(
            url_row, textvariable=self.url_var, bg=PANEL_2, fg=TEXT,
            insertbackground=TEXT, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=GREEN, font=ui_font(10),
        )
        entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        btn = RoundedButton(
            url_row, "ИМПОРТ URL", self._import_url,
            width=160, height=36, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(9, True), radius=9,
        )
        btn.pack(side="right")
        self._buttons.append(btn)
        tk.Label(
            body,
            text="URL должен вести на ZIP с 12 PNG (wp/wn/... или skin.json).",
            bg=PANEL, fg=DIM, font=ui_font(8),
            justify="left", anchor="w",
        ).pack(anchor="w", pady=(4, 0))

        tk.Label(body, text="С КОМПЬЮТЕРА", bg=PANEL, fg=MUTED,
                 font=ui_font(9, True)).pack(anchor="w", pady=(14, 4))
        local_row = tk.Frame(body, bg=PANEL)
        local_row.pack(fill="x")
        btn = RoundedButton(
            local_row, "ВЫБРАТЬ ZIP", self._import_zip_file,
            width=286, height=36, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(9, True), radius=9,
        )
        btn.pack(side="left")
        self._buttons.append(btn)
        btn = RoundedButton(
            local_row, "ВЫБРАТЬ ПАПКУ", self._import_folder,
            width=286, height=36, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(9, True), radius=9,
        )
        btn.pack(side="right")
        self._buttons.append(btn)

        self.status_var = tk.StringVar(value="Выбери источник набора.")
        self.status_label = tk.Label(
            body, textvariable=self.status_var, bg=PANEL, fg=MUTED,
            font=ui_font(10), justify="left", anchor="w",
            wraplength=560,
        )
        self.status_label.pack(side="bottom", fill="x", pady=(12, 0))

    def _set_status(self, text, colour=MUTED):
        if not self._alive:
            return
        self.status_var.set(text)
        self.status_label.configure(fg=colour)

    def _set_busy(self, busy, text=None):
        self._busy = busy
        for button in self._buttons:
            button.set_enabled(not busy)
        if text:
            self._set_status(text, YELLOW)

    def _import_chesscom(self):
        if self._busy:
            return
        if self.app._chesscom_pending:
            self._set_status("Chess.com уже загружается...", YELLOW)
            return
        self._set_busy(True, "Загрузка Chess.com Neo...")
        self.app.import_chesscom_async(self._chesscom_done)

    def _chesscom_done(self, ok, message):
        if not self._alive:
            return
        self._set_busy(False)
        if ok:
            self._set_status("Chess.com Neo сохранён и выбран.", GREEN)
            self.app.root.after(900, self.close)
        else:
            self._set_status(message, RED)

    def _import_url(self):
        if self._busy:
            return
        url = self.url_var.get().strip()
        if not url:
            self._set_status("Вставь ссылку на ZIP.", YELLOW)
            return
        self._set_busy(True, "Скачиваю набор...")
        self.app.run_background(
            lambda: import_zip_url(url), self._generic_done,
        )

    def _import_zip_file(self):
        if self._busy:
            return
        path = filedialog.askopenfilename(
            parent=self.frame,
            title="Импорт скина",
            filetypes=[("ZIP archives", "*.zip"), ("All files", "*.*")],
        )
        if not path:
            return
        self._set_busy(True, "Читаю ZIP...")
        self.app.run_background(
            lambda: import_zip_file(path), self._generic_done,
        )

    def _import_folder(self):
        if self._busy:
            return
        path = filedialog.askdirectory(
            parent=self.frame, title="Папка с 12 PNG-фигурами",
        )
        if not path:
            return
        self._set_busy(True, "Читаю папку...")
        self.app.run_background(
            lambda: import_folder(path), self._generic_done,
        )

    def _generic_done(self, skin_id, error):
        if error is not None:
            if self._alive:
                self._set_busy(False)
                self._set_status(str(error), RED)
            return
        self.app.skin_manager.reload()
        self.app.set_skin(skin_id)
        if not self._alive:
            return
        self._set_busy(False)
        skin = self.app.skin_manager.get(skin_id)
        self._set_status(
            f"Набор «{skin.name if skin else skin_id}» сохранён и выбран.",
            GREEN,
        )
        self.app.root.after(900, self.close)

    def close(self):
        if not self._alive:
            return
        self._alive = False
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
        self.app.on_import_closed()

    def force_close(self):
        self._alive = False
        try:
            self.frame.destroy()
        except tk.TclError:
            pass


# ============================================================
# SKIN EDITOR OVERLAY
# ============================================================

EDITOR_PALETTE = [
    (247, 247, 242, 255),
    (26, 26, 24, 255),
    (216, 212, 200, 255),
    (138, 136, 128, 255),
    (226, 88, 76, 255),
    (255, 138, 0, 255),
    (255, 212, 0, 255),
    (129, 182, 76, 255),
    (74, 144, 226, 255),
    (155, 89, 182, 255),
]
EDITOR_CHECK_A = "#d8d6cc"
EDITOR_CHECK_B = "#a6a49a"
EDITOR_BLANK = (0, 0, 0, 0)


def _blank_piece_image():
    return Image.new("RGBA", (PIECE_IMAGE_SIZE, PIECE_IMAGE_SIZE),
                     EDITOR_BLANK)


def _rgba_hex(colour):
    return "#{:02x}{:02x}{:02x}".format(colour[0], colour[1], colour[2])


class EditorOverlay:
    def __init__(self, app):
        self.app = app
        self.manager = app.skin_manager
        self._alive = True
        self._dirty = False
        self._display_after = None
        self._display_photo = None
        self._stroking = False
        self._last_point = None
        self._confirm = None
        self._delete_confirm = None
        self._slot_photos = {}
        self._preview_photos = {}
        self._swatches = []
        self._custom_swatch = None
        self.tool = "brush"
        self.colour = (247, 247, 242, 255)
        self.brush_size = 6
        self.undo = []
        self.redo = []

        active = app.skin
        self.existing_id = None
        self.existing_path = None
        if active.is_image and not active.builtin:
            self.base_skin = active
            self.existing_id = active.id
            self.existing_path = active.path
            default_name = active.name
        else:
            self.base_skin = active if active.is_image else self.manager.get(CHESSCOM_SKIN_ID)
            default_name = (f"{self.base_skin.name} — мой"
                            if self.base_skin else "Мой скин")
        self.base_images = (
            self.base_skin.copy_images()
            if self.base_skin else {code: _blank_piece_image() for code in PIECE_CODES}
        )
        self.images = {
            code: image.copy() for code, image in self.base_images.items()
        }
        self.original_name = default_name
        self.name_var = tk.StringVar(value=default_name)
        self.piece = "wP"

        self.frame = tk.Frame(app.root, bg="#0d0d0c")
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.frame.lift()
        self.content = tk.Frame(self.frame, bg=ROOT_BG)
        self.content.place(relx=0.5, rely=0.5, anchor="center",
                           width=1120, height=720)
        self._build()
        self._select_piece("wP")
        self._update_tool_buttons()
        self._update_history_buttons()
        self._update_delete_button()
        self._update_dirty()

    def _build(self):
        header = tk.Frame(self.content, bg=ROOT_BG, height=54)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="РЕДАКТОР СКИНОВ", bg=ROOT_BG, fg=TEXT,
                 font=ui_font(17, True)).pack(side="left")

        name_box = tk.Frame(header, bg=ROOT_BG)
        name_box.pack(side="left", padx=(22, 0))
        tk.Label(name_box, text="НАЗВАНИЕ", bg=ROOT_BG, fg=MUTED,
                 font=ui_font(8, True)).pack(side="left")
        self.name_entry = tk.Entry(
            name_box, textvariable=self.name_var, bg=PANEL_2, fg=TEXT,
            insertbackground=TEXT, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=GREEN, font=ui_font(10), width=26,
        )
        self.name_entry.pack(side="left", padx=(6, 0), ipady=4)

        self.close_btn = RoundedButton(
            header, "×", self.close, width=34, height=34, bg=ROOT_BG,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(18), radius=9,
        )
        self.close_btn.pack(side="right")
        base_name = self.base_skin.name if self.base_skin else "пустой набор"
        if len(base_name) > 30:
            base_name = base_name[:29] + "…"
        tk.Label(header, text=f"База: {base_name}", bg=ROOT_BG, fg=DIM,
                 font=ui_font(8)).pack(side="right", padx=(0, 12))

        body = tk.Frame(self.content, bg=ROOT_BG)
        body.pack(fill="both", expand=True, padx=24, pady=(4, 16))

        left = tk.Frame(body, bg=PANEL, width=220)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Label(left, text="ФИГУРЫ", bg=PANEL, fg=MUTED,
                 font=ui_font(8, True)).pack(anchor="w", padx=12, pady=(10, 4))
        grid = tk.Frame(left, bg=PANEL)
        grid.pack(padx=8)
        self.slots = {}
        for index, code in enumerate(PIECE_CODES):
            row, col = divmod(index, 3)
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=row, column=col, padx=2, pady=2)
            thumb = tk.Canvas(cell, width=62, height=62, bg=PANEL,
                              highlightthickness=0, bd=0, cursor="hand2")
            thumb.pack()
            label = tk.Label(cell, text=PIECE_LABELS[code], bg=PANEL,
                             fg=MUTED, font=ui_font(7))
            label.pack(pady=(1, 0))
            thumb.bind("<Button-1>", lambda _event, c=code: self._select_piece(c))
            self.slots[code] = (thumb, label)

        tk.Frame(body, bg=ROOT_BG, width=12).pack(side="left", fill="y")

        center = tk.Frame(body, bg=ROOT_BG, width=516)
        center.pack(side="left", fill="both", expand=True)

        top = tk.Frame(center, bg=ROOT_BG)
        top.pack(fill="x")
        self.piece_title_var = tk.StringVar(value="")
        tk.Label(top, textvariable=self.piece_title_var, bg=ROOT_BG,
                 fg=TEXT, font=ui_font(11, True)).pack(side="left")
        tk.Label(top, text=f"{PIECE_IMAGE_SIZE}×{PIECE_IMAGE_SIZE}",
                 bg=ROOT_BG, fg=DIM, font=ui_font(8)).pack(
            side="left", padx=(8, 0))
        self.dirty_var = tk.StringVar(value="")
        self.dirty_label = tk.Label(top, textvariable=self.dirty_var,
                                    bg=ROOT_BG, fg=MUTED,
                                    font=ui_font(8, True))
        self.dirty_label.pack(side="right")

        self.canvas = tk.Canvas(
            center, width=512, height=512, bg=EDITOR_CHECK_B,
            highlightthickness=1, highlightbackground=BORDER, bd=0,
        )
        self.canvas.pack(pady=(4, 0))
        square = 32
        for row in range(16):
            for col in range(16):
                colour = EDITOR_CHECK_A if (row + col) % 2 == 0 else EDITOR_CHECK_B
                self.canvas.create_rectangle(
                    col * square, row * square,
                    (col + 1) * square, (row + 1) * square,
                    fill=colour, outline="",
                )
        self._img_item = self.canvas.create_image(0, 0, anchor="nw")
        self._cursor_item = self.canvas.create_oval(
            0, 0, 0, 0, outline="#ffffff", width=2, state="hidden",
        )
        self.canvas.bind("<Button-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)
        self.canvas.bind("<Motion>", self._on_canvas_motion)
        self.canvas.bind("<Leave>", self._on_canvas_leave)

        toolbar = tk.Frame(center, bg=ROOT_BG)
        toolbar.pack(fill="x", pady=(8, 0))
        tools_row = tk.Frame(toolbar, bg=ROOT_BG)
        tools_row.pack(fill="x")
        self.tool_buttons = {}
        for key, label in (("brush", "КИСТЬ"), ("eraser", "ЛАСТИК"),
                           ("fill", "ЗАЛИВКА")):
            btn = RoundedButton(
                tools_row, label, lambda k=key: self._set_tool(k),
                width=74, height=28, bg=ROOT_BG,
                fill="#33312d", hover="#45423e", fg=TEXT,
                font=ui_font(8, True), radius=8,
            )
            btn.pack(side="left", padx=(0, 4))
            self.tool_buttons[key] = btn

        history_row = tk.Frame(tools_row, bg=ROOT_BG)
        history_row.pack(side="right")
        self.undo_btn = RoundedButton(
            history_row, "ОТМЕНА", self._undo, width=72, height=28,
            bg=ROOT_BG, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        self.undo_btn.pack(side="left", padx=(0, 4))
        self.redo_btn = RoundedButton(
            history_row, "ВЕРНУТЬ", self._redo, width=72, height=28,
            bg=ROOT_BG, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        self.redo_btn.pack(side="left", padx=(0, 4))
        self.clear_btn = RoundedButton(
            history_row, "ОЧИСТИТЬ", self._clear_piece, width=78, height=28,
            bg=ROOT_BG, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        self.clear_btn.pack(side="left")

        colours_row = tk.Frame(toolbar, bg=ROOT_BG)
        colours_row.pack(fill="x", pady=(6, 0))
        tk.Label(colours_row, text="ЦВЕТ", bg=ROOT_BG, fg=MUTED,
                 font=ui_font(8, True)).pack(side="left")
        swatch_box = tk.Frame(colours_row, bg=ROOT_BG)
        swatch_box.pack(side="left", padx=(6, 0))
        for colour in EDITOR_PALETTE:
            swatch = tk.Canvas(swatch_box, width=22, height=22, bg=ROOT_BG,
                               highlightthickness=0, bd=0, cursor="hand2")
            swatch.pack(side="left", padx=(0, 3))
            swatch.bind("<Button-1>", lambda _event, c=colour: self._set_colour(c))
            self._swatches.append((swatch, colour))
        self._custom_swatch = tk.Canvas(
            swatch_box, width=22, height=22, bg=ROOT_BG,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        self._custom_swatch.pack(side="left")
        self._custom_swatch.bind("<Button-1>", self._choose_colour)
        self._draw_swatches()

        size_box = tk.Frame(colours_row, bg=ROOT_BG)
        size_box.pack(side="right")
        tk.Label(size_box, text="КИСТЬ", bg=ROOT_BG, fg=MUTED,
                 font=ui_font(8, True)).pack(side="left")
        self.size_stepper = Stepper(
            size_box, self.brush_size, 1, 16, 1, "",
            self._set_brush_size, ROOT_BG,
        )
        self.size_stepper.pack(side="left", padx=(6, 0))

        tk.Frame(body, bg=ROOT_BG, width=12).pack(side="left", fill="y")

        right = tk.Frame(body, bg=PANEL, width=300)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        tk.Label(right, text="ФИГУРА", bg=PANEL, fg=MUTED,
                 font=ui_font(8, True)).pack(anchor="w", padx=14, pady=(12, 4))
        actions = tk.Frame(right, bg=PANEL)
        actions.pack(fill="x", padx=14)
        import_btn = RoundedButton(
            actions, "ИМПОРТ PNG", self._import_piece,
            width=134, height=30, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        import_btn.pack(side="left")
        base_btn = RoundedButton(
            actions, "ИЗ БАЗЫ", self._reset_piece,
            width=134, height=30, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        base_btn.pack(side="right")

        tk.Label(right, text="ПРЕДПРОСМОТР", bg=PANEL, fg=MUTED,
                 font=ui_font(8, True)).pack(anchor="w", padx=14, pady=(12, 4))
        board_light, board_dark = (
            self.base_skin.board if self.base_skin is not None
            else (LIGHT_SQUARE, DARK_SQUARE)
        )
        self.preview_canvas = tk.Canvas(
            right, width=240, height=240, bg=board_light,
            highlightthickness=1, highlightbackground=BORDER, bd=0,
        )
        self.preview_canvas.pack(padx=14)
        for row in range(8):
            for col in range(8):
                base = board_light if (row + col) % 2 == 0 else board_dark
                self.preview_canvas.create_rectangle(
                    col * 30, row * 30, (col + 1) * 30, (row + 1) * 30,
                    fill=base, outline="",
                )
        self._refresh_preview()

        save_box = tk.Frame(right, bg=PANEL)
        save_box.pack(side="bottom", fill="x", padx=14, pady=(0, 14))
        self.save_status_var = tk.StringVar(value="")
        self.save_status_label = tk.Label(
            save_box, textvariable=self.save_status_var, bg=PANEL, fg=MUTED,
            font=ui_font(8), justify="left", anchor="w", wraplength=272,
        )
        self.save_status_label.pack(fill="x", pady=(0, 6))
        save = RoundedButton(
            save_box, "СОХРАНИТЬ", lambda: self._save(False),
            width=272, height=40, bg=PANEL,
            fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(10, True), radius=9,
        )
        save.pack()
        save_as = RoundedButton(
            save_box, "СОХРАНИТЬ КАК", lambda: self._save(True),
            width=272, height=32, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(8, True), radius=8,
        )
        save_as.pack(pady=(5, 0))
        self.delete_btn = RoundedButton(
            save_box, "УДАЛИТЬ СКИН", self._ask_delete,
            width=272, height=30, bg=PANEL,
            fill="#3a2422", hover="#8f3129", fg="#ffb4aa",
            font=ui_font(8, True), radius=8,
            disabled_fill="#242321", disabled_fg="#5f5b55",
        )
        self.delete_btn.pack(pady=(5, 0))
        self.delete_hint = tk.Label(
            save_box, text="", bg=PANEL, fg=DIM, font=ui_font(8),
            justify="left", anchor="w", wraplength=272,
        )
        self.delete_hint.pack(fill="x", pady=(3, 0))

    # ---------- rendering ----------

    def _refresh_display(self):
        if not self._alive:
            return
        image = self.images[self.piece].resize(
            (512, 512), Image.LANCZOS
        )
        self._display_photo = ImageTk.PhotoImage(image)
        self.canvas.itemconfigure(self._img_item, image=self._display_photo)
        self.canvas.tag_raise(self._cursor_item)

    def _request_display(self):
        if self._display_after is None and self._alive:
            self._display_after = self.app.root.after(28, self._flush_display)

    def _flush_display(self):
        self._display_after = None
        self._refresh_display()

    def _refresh_slot(self, code):
        thumb, label = self.slots[code]
        thumb.delete("all")
        selected = code == self.piece
        round_rect(thumb, 1, 1, 61, 61, 8, fill="#1b1b19",
                   outline=YELLOW if selected else BORDER,
                   width=2 if selected else 1)
        image = self.images[code].resize((54, 54), Image.LANCZOS)
        photo = ImageTk.PhotoImage(image)
        self._slot_photos[code] = photo
        thumb.create_image(31, 31, image=photo)
        label.configure(fg=TEXT if selected else MUTED)

    def _refresh_all_slots(self):
        for code in PIECE_CODES:
            self._refresh_slot(code)

    def _preview_piece_code(self, piece):
        return piece_code(piece)

    def _refresh_preview(self):
        if not self._alive:
            return
        self.preview_canvas.delete("pieces")
        self._preview_photos = {}
        for code in PIECE_CODES:
            image = self.images[code].resize((26, 26), Image.LANCZOS)
            self._preview_photos[code] = ImageTk.PhotoImage(image)
        starting = [
            list("rnbqkbnr"),
            list("pppppppp"),
            list("........"),
            list("........"),
            list("........"),
            list("........"),
            list("PPPPPPPP"),
            list("RNBQKBNR"),
        ]
        for row in range(8):
            for col in range(8):
                piece = starting[row][col]
                if piece == ".":
                    continue
                code = self._preview_piece_code(piece)
                self.preview_canvas.create_image(
                    col * 30 + 15, row * 30 + 15,
                    image=self._preview_photos[code], tags=("pieces",),
                )

    def _draw_swatches(self):
        for swatch, colour in self._swatches:
            swatch.delete("all")
            round_rect(swatch, 2, 2, 20, 20, 5, fill=_rgba_hex(colour),
                       outline="")
            selected = colour == self.colour
            round_rect(swatch, 1, 1, 21, 21, 6, fill="",
                       outline=YELLOW if selected else BORDER,
                       width=2 if selected else 1)
        self._custom_swatch.delete("all")
        custom_selected = self.colour not in EDITOR_PALETTE
        round_rect(self._custom_swatch, 2, 2, 20, 20, 5,
                   fill=_rgba_hex(self.colour) if custom_selected else "#33312d",
                   outline="")
        self._custom_swatch.create_text(
            11, 11, text="+", fill="#ffffff" if custom_selected else TEXT,
            font=ui_font(12, True),
        )
        round_rect(self._custom_swatch, 1, 1, 21, 21, 6, fill="",
                   outline=YELLOW if custom_selected else BORDER,
                   width=2 if custom_selected else 1)

    # ---------- piece selection and tools ----------

    def _select_piece(self, code):
        self.piece = code
        self.piece_title_var.set(PIECE_LABELS[code])
        self._refresh_all_slots()
        self._refresh_display()

    def _set_tool(self, tool):
        self.tool = tool
        self._update_tool_buttons()

    def _update_tool_buttons(self):
        for key, button in self.tool_buttons.items():
            if key == self.tool:
                button.set_colors(GREEN, GREEN_HOVER, GREEN_TEXT)
            else:
                button.set_colors("#33312d", "#45423e", TEXT)

    def _set_colour(self, colour):
        self.colour = colour
        if self.tool == "eraser":
            self._set_tool("brush")
        self._draw_swatches()

    def _choose_colour(self):
        result = colorchooser.askcolor(
            parent=self.frame, title="Цвет кисти",
            color=_rgba_hex(self.colour),
        )
        if result and result[0]:
            red, green, blue = (int(value) for value in result[0])
            self._set_colour((red, green, blue, 255))

    def _set_brush_size(self, value):
        self.brush_size = max(1, int(value))

    def _update_history_buttons(self):
        self.undo_btn.set_enabled(bool(self.undo))
        self.redo_btn.set_enabled(bool(self.redo))

    def _update_dirty(self):
        if self._dirty:
            self.dirty_var.set("НЕ СОХРАНЕНО")
            self.dirty_label.configure(fg=RED)
        else:
            self.dirty_var.set("СОХРАНЕНО")
            self.dirty_label.configure(fg=MUTED)

    # ---------- drawing ----------

    def _canvas_point(self, event):
        x = int(max(0, min(PIECE_IMAGE_SIZE - 1, event.x / 2)))
        y = int(max(0, min(PIECE_IMAGE_SIZE - 1, event.y / 2)))
        return x, y

    def _update_cursor(self, event):
        x, y = event.x, event.y
        radius = self.brush_size if self.tool != "fill" else 5
        self.canvas.coords(
            self._cursor_item, x - radius, y - radius,
            x + radius, y + radius,
        )
        self.canvas.itemconfigure(self._cursor_item, state="normal")
        self.canvas.tag_raise(self._cursor_item)

    def _on_canvas_motion(self, event):
        self._update_cursor(event)

    def _on_canvas_leave(self, _event):
        self.canvas.itemconfigure(self._cursor_item, state="hidden")

    def _stroke_colour(self):
        return EDITOR_BLANK if self.tool == "eraser" else self.colour

    def _on_canvas_press(self, event):
        if not self._alive:
            return
        x, y = self._canvas_point(event)
        if self.tool == "fill":
            self._push_undo()
            self._flood_fill(x, y, self.colour)
            self._request_display()
            self._commit_edit()
            return
        self._push_undo()
        self._stroking = True
        self._last_point = (x, y)
        draw = ImageDraw.Draw(self.images[self.piece])
        radius = max(1.0, self.brush_size / 2.0)
        draw.ellipse(
            [x - radius, y - radius, x + radius, y + radius],
            fill=self._stroke_colour(),
        )
        self._request_display()

    def _on_canvas_drag(self, event):
        self._update_cursor(event)
        if not self._stroking or self._last_point is None:
            return
        x, y = self._canvas_point(event)
        draw = ImageDraw.Draw(self.images[self.piece])
        draw.line(
            [self._last_point, (x, y)], fill=self._stroke_colour(),
            width=max(1, self.brush_size), joint="curve",
        )
        radius = max(1.0, self.brush_size / 2.0)
        draw.ellipse(
            [x - radius, y - radius, x + radius, y + radius],
            fill=self._stroke_colour(),
        )
        self._last_point = (x, y)
        self._request_display()

    def _on_canvas_release(self, _event):
        if not self._stroking:
            return
        self._stroking = False
        self._last_point = None
        self._commit_edit()

    def _push_undo(self):
        self.undo.append((self.piece, self.images[self.piece].copy()))
        if len(self.undo) > 40:
            self.undo.pop(0)
        self.redo.clear()
        self._update_history_buttons()

    def _undo(self):
        if not self.undo:
            return
        code, image = self.undo.pop()
        self.redo.append((code, self.images[code].copy()))
        self.images[code] = image
        self._select_piece(code)
        self._commit_edit()

    def _redo(self):
        if not self.redo:
            return
        code, image = self.redo.pop()
        self.undo.append((code, self.images[code].copy()))
        self.images[code] = image
        self._select_piece(code)
        self._commit_edit()

    def _flood_fill(self, x, y, colour):
        image = self.images[self.piece]
        pixels = image.load()
        target = pixels[x, y]
        if target == colour:
            return

        def close(a, b):
            if a[3] == 0 and b[3] == 0:
                return True
            return all(abs(a[i] - b[i]) <= 12 for i in range(4))

        size = PIECE_IMAGE_SIZE
        seen = bytearray(size * size)
        stack = [(x, y)]
        while stack:
            px, py = stack.pop()
            if px < 0 or py < 0 or px >= size or py >= size:
                continue
            index = py * size + px
            if seen[index]:
                continue
            seen[index] = 1
            if not close(pixels[px, py], target):
                continue
            pixels[px, py] = colour
            stack.append((px + 1, py))
            stack.append((px - 1, py))
            stack.append((px, py + 1))
            stack.append((px, py - 1))

    def _commit_edit(self):
        self._dirty = True
        self._update_dirty()
        self._refresh_slot(self.piece)
        self._refresh_preview()
        self._update_history_buttons()

    def _clear_piece(self):
        self._push_undo()
        self.images[self.piece] = _blank_piece_image()
        self._request_display()
        self._commit_edit()

    def _reset_piece(self):
        self._push_undo()
        image = self.base_images.get(self.piece)
        self.images[self.piece] = image.copy() if image else _blank_piece_image()
        self._request_display()
        self._commit_edit()

    def _import_piece(self):
        path = filedialog.askopenfilename(
            parent=self.frame, title="Импорт фигуры",
            filetypes=[
                ("Images", "*.png *.jpg *.jpeg *.webp *.gif *.bmp"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            with open(path, "rb") as handle:
                data = handle.read(MAX_IMAGE_BYTES + 1)
            image = load_piece_bytes(data)
        except Exception as exc:
            self._set_save_status(str(exc), RED)
            return
        self._push_undo()
        self.images[self.piece] = image
        self._request_display()
        self._commit_edit()
        self._set_save_status("Фигура импортирована.", MUTED)

    # ---------- save ----------

    def _set_save_status(self, text, colour=MUTED):
        if not self._alive:
            return
        self.save_status_var.set(text)
        self.save_status_label.configure(fg=colour)

    def _save(self, as_copy):
        name = self.name_var.get().strip() or "Мой скин"
        if as_copy:
            if self.existing_id and name == self.original_name:
                name = name + " копия"
            self.name_var.set(name)
            existing_path = None
        else:
            existing_path = self.existing_path
        try:
            skin_id = import_skin_images(
                name, self.images, "user", existing_path=existing_path,
            )
        except Exception as exc:
            self._set_save_status(str(exc), RED)
            return
        self.app.skin_manager.reload()
        self.app.set_skin(skin_id)
        self.existing_id = skin_id
        self.existing_path = SKINS_DIR / skin_id
        self.original_name = name
        self.name_var.set(name)
        self._dirty = False
        self._update_delete_button()
        self._update_dirty()
        self._set_save_status("Сохранено и выбрано.", GREEN)

    # ---------- delete skin ----------

    def _can_delete_skin(self):
        if not self.existing_id:
            return False
        if self.existing_id in (CLASSIC_SKIN_ID, CHESSCOM_SKIN_ID):
            return False
        skin = self.manager.get(self.existing_id)
        return bool(skin is not None and not skin.builtin
                    and skin.path is not None)

    def _update_delete_button(self):
        if not hasattr(self, "delete_btn"):
            return
        allowed = self._can_delete_skin()
        self.delete_btn.set_enabled(allowed)
        self.delete_btn.set_text("УДАЛИТЬ СКИН")
        if allowed:
            hint = "Удаляет сохранённый пользовательский скин."
        elif not self.existing_id:
            hint = "Сначала сохраните скин — потом его можно удалить."
        else:
            hint = "Встроенный скин и Chess.com Neo удалить нельзя."
        if hasattr(self, "delete_hint"):
            self.delete_hint.configure(text=hint)

    def _ask_delete(self):
        if not self._can_delete_skin():
            self._set_save_status(
                "Этот набор нельзя удалить: он встроенный или ещё не сохранён.",
                MUTED,
            )
            return
        if self._delete_confirm is not None:
            return
        confirm = tk.Frame(self.frame, bg="#0d0d0c")
        confirm.place(x=0, y=0, relwidth=1, relheight=1)
        confirm.lift()
        card = tk.Frame(confirm, bg=PANEL,
                        highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center",
                   width=480, height=250)
        tk.Label(card, text="УДАЛИТЬ СКИН?", bg=PANEL, fg=TEXT,
                 font=ui_font(16, True)).pack(padx=24, pady=(24, 4),
                                               anchor="w")
        name = self.name_var.get().strip() or self.original_name
        tk.Label(card, text=f"«{name}»", bg=PANEL, fg=YELLOW,
                 font=ui_font(13, True)).pack(padx=24, anchor="w")
        tk.Label(card,
                 text="Папка скина будет удалена без возможности "
                      "восстановления.\n"
                      + ("Несохранённые изменения тоже будут потеряны."
                         if self._dirty else
                         "Сохранённый набор исчезнет из коллекции."),
                 bg=PANEL, fg=MUTED, font=ui_font(10), justify="left",
                 anchor="w").pack(padx=24, pady=(8, 0), anchor="w")
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=24, pady=(22, 0))
        RoundedButton(
            row, "ОТМЕНА", self._hide_delete_confirm,
            width=205, height=40, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(9, True), radius=9,
        ).pack(side="left")
        RoundedButton(
            row, "УДАЛИТЬ", self._do_delete,
            width=205, height=40, bg=PANEL,
            fill=RED, hover="#f06a5e", fg="#ffffff",
            font=ui_font(9, True), radius=9,
        ).pack(side="right")
        self._delete_confirm = confirm

    def _hide_delete_confirm(self):
        if self._delete_confirm is not None:
            try:
                self._delete_confirm.destroy()
            except tk.TclError:
                pass
            self._delete_confirm = None

    def _do_delete(self):
        skin_id = self.existing_id
        self._hide_delete_confirm()
        if not skin_id:
            return
        if self.app.delete_skin(skin_id):
            self._dirty = False
            self._do_close()
        else:
            self._set_save_status("Не удалось удалить скин.", RED)

    # ---------- close ----------

    def _show_confirm(self):
        if self._confirm is not None:
            return
        confirm = tk.Frame(self.frame, bg="#0d0d0c")
        confirm.place(x=0, y=0, relwidth=1, relheight=1)
        confirm.lift()
        card = tk.Frame(confirm, bg=PANEL,
                        highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center",
                   width=460, height=220)
        tk.Label(card, text="ЕСТЬ НЕСОХРАНЁННЫЕ ИЗМЕНЕНИЯ",
                 bg=PANEL, fg=TEXT, font=ui_font(14, True)).pack(
            padx=24, pady=(26, 6), anchor="w")
        tk.Label(card, text="Выйти без сохранения скина?",
                 bg=PANEL, fg=MUTED, font=ui_font(10)).pack(
            padx=24, anchor="w")
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=24, pady=(24, 0))
        stay = RoundedButton(
            row, "ОСТАТЬСЯ", self._hide_confirm,
            width=198, height=40, bg=PANEL,
            fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(9, True), radius=9,
        )
        stay.pack(side="right")
        leave = RoundedButton(
            row, "ВЫЙТИ", self._do_close,
            width=198, height=40, bg=PANEL,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(9, True), radius=9,
        )
        leave.pack(side="left")
        self._confirm = confirm

    def _hide_confirm(self):
        if self._confirm is not None:
            try:
                self._confirm.destroy()
            except tk.TclError:
                pass
            self._confirm = None

    def close(self):
        if self._delete_confirm is not None:
            self._hide_delete_confirm()
            return
        if self._confirm is not None:
            self._hide_confirm()
            return
        if self._dirty:
            self._show_confirm()
            return
        self._do_close()

    def _do_close(self):
        if self._display_after is not None:
            try:
                self.app.root.after_cancel(self._display_after)
            except tk.TclError:
                pass
            self._display_after = None
        self._alive = False
        self._hide_confirm()
        self._hide_delete_confirm()
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
        self.app.on_editor_closed()

    def force_close(self):
        if self._display_after is not None:
            try:
                self.app.root.after_cancel(self._display_after)
            except tk.TclError:
                pass
            self._display_after = None
        self._alive = False
        self._hide_confirm()
        self._hide_delete_confirm()
        try:
            self.frame.destroy()
        except tk.TclError:
            pass


# ============================================================
# MAIN APPLICATION
# ============================================================

class ChessApp:
    def __init__(self, root):
        self.root = root
        init_fonts()

        self.settings = GameSettings()
        state = read_state()
        try:
            zoom = int(state.get("ui_scale", 100))
        except (TypeError, ValueError):
            zoom = 100
        self.settings.ui_scale = max(MIN_UI_ZOOM, min(MAX_UI_ZOOM, zoom))
        for attr in ("sound_enabled", "animations_enabled",
                     "time_stop_enabled"):
            if isinstance(state.get(attr), bool):
                setattr(self.settings, attr, state[attr])
        if state.get("sound_pack") in ("chesscom", "duolingo", "park", "synth"):
            self.settings.sound_pack = state["sound_pack"]
        if state.get("animation_pack") in ("chesscom", "duolingo", "park"):
            self.settings.animation_pack = state["animation_pack"]
        for attr in ("four_auto_queen", "four_points", "four_castling",
                     "four_double_pawn", "four_en_passant"):
            if isinstance(state.get(attr), bool):
                setattr(self.settings, attr, state[attr])
        if state.get("four_map") in FOUR_VARIANTS:
            self.settings.four_map = state["four_map"]
        if isinstance(state.get("sound_volume"), int):
            self.settings.sound_volume = max(0, min(100,
                                                    state["sound_volume"]))
        self.game = ChessGame()
        self.game.time_stop_enabled = bool(self.settings.time_stop_enabled)
        ensure_bundled_chesscom_skin()
        self.skin_manager = SkinManager()
        self.skin = self.skin_manager.active()
        self.selected = None
        self._destinations = set()
        self._cursor = ""
        self._toast_frame = None
        self._toast_after = None
        self._banner = None
        self._banner_visible = False
        self._pending_game_over = False
        self._upgrader = None
        self._settings_overlay = None
        self._import_overlay = None
        self._editor = None
        self.four_window = None
        self.network = None
        self._network_overlay = None
        self.my_color = None
        self.online_players = []
        self.opponent_skin = None
        self.opponent_skin_id = None
        self._peer_skins = {}
        self._net_seq = {}
        self.chat_log = []
        self._chat_panels = []
        self._network_chat_overlay = None
        self.sound = SoundManager(self.settings)
        self._promotion = None
        self._promotion_visible = False
        self._promotion_card = None
        self._fx_generation = 0
        self._animating = False
        self._anim_hide = set()
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_pick_after = None
        self._drag_return_after = None
        self._drag_scale = 1.0
        self._drag_pos = None
        self._pending_drop = None
        self._last_move_meta = None
        self.last_upgrade_deposit = None
        self.last_upgrade_target = "Q"
        self._chesscom_pending = False
        self._skin_status = ""
        self._skin_user_selected = False
        self._task_queue = queue.Queue()
        self._poll_after = None
        self._auto_after = None
        self.S = 1.0
        self._window_size = (WINDOW_W, WINDOW_H)
        self._resize_after = None
        self._zoom_after = None
        self._rebuilding = False
        self._is_fullscreen = False
        self.cell = float(CELL)
        self.board_px = BOARD_SIZE

        self.root.title(f"{APP_TITLE} — v{APP_VERSION}")
        self.root.configure(bg=ROOT_BG)
        self._icon_photo = None
        self._set_window_icon()
        try:
            # Floating window on X11 tiling compositors (Hyprland/Sway).
            # The window is resizable and can be stretched/fullscreened.
            if self.root.tk.call("tk", "windowingsystem") == "x11":
                self.root.attributes("-type", "dialog")
        except tk.TclError:
            pass
        self.root.resizable(True, True)
        self.root.minsize(WINDOW_W, WINDOW_H)
        self._center_window()
        self.root.update_idletasks()
        self._window_size = (self.root.winfo_width(), self.root.winfo_height())
        self.S = self._compute_scale()

        self._build_main()
        self._bind_events()
        self.refresh()
        self._poll_after = self.root.after(120, self._poll_tasks)
        self._auto_after = self.root.after(350, self._maybe_auto_import_chesscom)
        if (self.settings.sound_pack == "chesscom"
                and self.settings.sound_enabled
                and not self.sound.has_pack()):
            self.root.after(1400, self._download_sound_pack)

    def _download_sound_pack(self):
        if (self.settings.sound_pack != "chesscom"
                or not self.settings.sound_enabled
                or self.sound.has_pack()):
            return
        self.run_background(self.sound.download_pack,
                            self._sound_pack_done)

    def _sound_pack_done(self, ok, error):
        if ok:
            self.toast("Звуки Chess.com загружены", GREEN, 1800)
        else:
            self.toast("Звуки Chess.com недоступны — используется синтез",
                       YELLOW, 3000)

    def _set_window_icon(self):
        icon = resource_path("chess-upgrader.png")
        if not icon.is_file():
            return
        try:
            self._icon_photo = tk.PhotoImage(file=str(icon))
            self.root.iconphoto(True, self._icon_photo)
        except tk.TclError:
            self._icon_photo = None

    def _center_window(self):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        # Open comfortably large on desktop screens instead of always at the
        # 1174x768 minimum: the whole layout (and every font) scales with S,
        # which is what makes the UI readable on 1080p/1440p Windows displays.
        width = min(max(WINDOW_W, int(sw * 0.86)), 1920)
        height = min(max(WINDOW_H, int(sh * 0.86)), 1200)
        width = min(width, max(WINDOW_W, sw - 40))
        height = min(height, max(WINDOW_H, sh - 80))
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # ---------- build main ----------

    def _build_main(self):
        self.status_var = tk.StringVar(value="")
        self.status_sub_var = tk.StringVar(value="")
        self.rules_var = tk.StringVar(value="")

        main_w = max(720, int(BASE_MAIN_W * self.S))
        main_h = max(560, int(BASE_MAIN_H * self.S))
        topbar_h = max(46, int(58 * self.S))
        content_h = max(360, main_h - topbar_h)
        bar_h = max(20, int(BASE_BAR * self.S))
        bar_gap = max(2, int(BASE_BAR_GAP * self.S))
        board_px = max(180, content_h - 2 * bar_h - 2 * bar_gap)
        rail_w = max(90, int(BASE_RAIL_W * self.S))
        gap = max(6, int(BASE_GAP * self.S))
        side_cap = max(240, int(330 * self.S))
        side_w = max(240, min(side_cap,
                              main_w - rail_w - 2 * gap - board_px))
        content_w = rail_w + board_px + side_w + 2 * gap
        main_w = max(720, content_w)

        self.cell = board_px / 8.0
        self.board_px = board_px
        self._metrics = {
            "main_w": main_w, "main_h": main_h, "topbar_h": topbar_h,
            "content_h": content_h, "bar_h": bar_h,
            "bar_gap": bar_gap, "board_px": board_px, "rail_w": rail_w,
            "gap": gap, "side_w": side_w,
        }

        self.main = tk.Frame(self.root, bg=ROOT_BG,
                             width=main_w, height=main_h)
        self.main.place(relx=0.5, rely=0.5, anchor="center")
        self.main.pack_propagate(False)

        self.topbar = tk.Frame(self.main, bg=TOPBAR_BG, height=topbar_h)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)
        self._build_topbar()
        tk.Frame(self.main, bg=BORDER, height=max(1, self._px(1))).pack(
            fill="x")

        content = tk.Frame(self.main, bg=ROOT_BG)
        content.pack(fill="both", expand=True)

        self.skin_rail = tk.Frame(
            content, bg=PANEL, width=rail_w, height=content_h,
        )
        self.skin_rail.pack(side="left", fill="y")
        self.skin_rail.pack_propagate(False)
        self._build_skin_rail()
        tk.Frame(content, bg=ROOT_BG, width=gap).pack(side="left", fill="y")

        self.board_col = tk.Frame(content, bg=ROOT_BG,
                                  width=board_px, height=content_h)
        self.board_col.pack(side="left", fill="y")
        self.board_col.pack_propagate(False)

        self.side = tk.Frame(content, bg=PANEL, width=side_w,
                             height=content_h)
        self.side.pack(side="left", fill="y", padx=(gap, 0))
        self.side.pack_propagate(False)

        self.player_ui = {}
        self.top_bar = self._build_player_bar("b")
        self.top_bar.pack(fill="x")
        tk.Frame(self.board_col, bg=ROOT_BG, height=bar_gap).pack()
        self.board_wrap = tk.Frame(self.board_col, bg=ROOT_BG,
                                   width=board_px, height=board_px)
        self.board_wrap.pack()
        self.board_wrap.pack_propagate(False)
        self.canvas = tk.Canvas(
            self.board_wrap, width=board_px, height=board_px,
            bg=self.skin.board[0], highlightthickness=0, bd=0,
        )
        self.canvas.pack()
        tk.Frame(self.board_col, bg=ROOT_BG, height=bar_gap).pack()
        self.bottom_bar = self._build_player_bar("w")
        self.bottom_bar.pack(fill="x")

        self._build_side_panel()
        self._bind_board_events()

    def _build_topbar(self):
        px = self._px
        sf = self._sf
        bar = self.topbar
        brand = tk.Frame(bar, bg=TOPBAR_BG)
        brand.pack(side="left", padx=(px(16), 0))
        logo = tk.Canvas(brand, width=px(34), height=px(34),
                         bg=TOPBAR_BG, highlightthickness=0, bd=0)
        logo.pack(side="left")
        round_rect(logo, px(1), px(1), px(33), px(33), px(8),
                   fill=GREEN, outline="")
        logo.create_text(px(17), px(17), text="♛",
                         font=piece_font(max(10, px(25))),
                         fill="#ffffff")
        titles = tk.Frame(brand, bg=TOPBAR_BG)
        titles.pack(side="left", padx=(px(9), 0))
        tk.Label(titles, text="CHESS", bg=TOPBAR_BG, fg=TEXT,
                 font=sf(17, True)).pack(anchor="w")
        tk.Label(titles, text="UPGRADER EDITION", bg=TOPBAR_BG,
                 fg=GREEN, font=sf(8, True)).pack(anchor="w")

        nav = tk.Frame(bar, bg=TOPBAR_BG)
        nav.pack(side="left", padx=(px(26), 0))
        RoundedButton(
            nav, "ИГРАТЬ", lambda: None, width=px(92), height=max(24, px(32)),
            bg=TOPBAR_BG, fill=GREEN, hover=GREEN_HOVER,
            fg=GREEN_TEXT, font=sf(9, True), radius=px(7),
            border=GREEN,
        ).pack(side="left")
        RoundedButton(
            nav, "3–5 ИГРОКОВ", self.open_four,
            width=px(124), height=max(24, px(32)),
            bg=TOPBAR_BG, fill="#2a2825", hover="#3a3733", fg=TEXT,
            font=sf(9, True), radius=px(7),
        ).pack(side="left", padx=(px(6), 0))
        RoundedButton(
            nav, "СЕТЬ", self.open_network,
            width=px(76), height=max(24, px(32)),
            bg=TOPBAR_BG, fill="#2a2825", hover="#3a3733", fg=TEXT,
            font=sf(9, True), radius=px(7),
        ).pack(side="left", padx=(px(6), 0))

        right = tk.Frame(bar, bg=TOPBAR_BG)
        right.pack(side="right", padx=(0, px(14)))
        tk.Label(right, text=f"v{APP_VERSION}", bg=TOPBAR_BG, fg="#6f6a63",
                 font=sf(8)).pack(side="right", padx=(px(10), 0))
        RoundedButton(
            right, "НАСТРОЙКИ", self.open_settings,
            width=px(106), height=max(24, px(32)),
            bg=TOPBAR_BG, fill="#2a2825", hover="#3a3733", fg=TEXT,
            font=sf(8, True), radius=px(7),
        ).pack(side="right")

    # ---------- scaling / resize ----------

    def _sf(self, size, bold=False):
        return ui_font(max(1, int(round(size * self.S))), bold)

    def _px(self, value):
        return int(round(value * self.S))

    def _compute_scale(self, size=None):
        width, height = size if size else self._window_size
        width = max(1, width)
        height = max(1, height)
        fit = min(width / WINDOW_W, height / WINDOW_H)
        zoom = max(MIN_UI_ZOOM, min(MAX_UI_ZOOM,
                                    int(getattr(self.settings, "ui_scale", 100))))
        return max(0.45, fit * zoom / 100.0)

    def _on_root_configure(self, event):
        if event.widget is not self.root:
            return
        size = (event.width, event.height)
        if size == self._window_size:
            return
        self._window_size = size
        if self._rebuilding:
            return
        if self._resize_after is not None:
            try:
                self.root.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.root.after(150, self._apply_resize)

    def _apply_resize(self):
        self._resize_after = None
        if abs(self._compute_scale() - self.S) > 0.001:
            self._rebuild_main()
        if self._settings_overlay is not None:
            self._settings_overlay.relayout()

    def toggle_fullscreen(self):
        self._is_fullscreen = not self._is_fullscreen
        try:
            self.root.attributes("-fullscreen", self._is_fullscreen)
        except tk.TclError:
            self._is_fullscreen = False

    def _apply_zoom(self):
        self._zoom_after = None
        if abs(self._compute_scale() - self.S) <= 0.001:
            self.refresh()
        else:
            self._rebuild_main()
        if self._settings_overlay is not None:
            self._settings_overlay.relayout()

    def _lift_overlays(self):
        """A rebuilt main is created on top of sibling overlays; lift them back."""
        for overlay in (self._settings_overlay, self._import_overlay,
                        self._editor, self._upgrader):
            if overlay is not None:
                try:
                    overlay.frame.lift()
                except tk.TclError:
                    pass
        if self.four_window is not None:
            try:
                self.four_window.lift()
            except tk.TclError:
                pass

    def _rebuild_main(self):
        if self._rebuilding:
            return
        self._rebuilding = True
        try:
            self.S = self._compute_scale()
            self._hide_toast()
            banner_was = self._banner is not None
            if self._banner is not None:
                try:
                    self._banner.destroy()
                except tk.TclError:
                    pass
                self._banner = None
            self._banner_visible = False
            if self._promotion is not None:
                self._cancel_promotion(redraw=False)
            self._fx_generation += 1
            if self.main is not None:
                try:
                    self.main.destroy()
                except tk.TclError:
                    pass
            self.main = None
            self._cursor = ""
            self._build_main()
            self.refresh()
        finally:
            self._rebuilding = False
        self._lift_overlays()
        if banner_was and self.game.game_over:
            self.root.after(60, self._show_game_over_if_needed)

    # ---------- skins rail ----------

    def _build_skin_rail(self):
        px = self._px
        sf = self._sf
        card_w = px(146)
        header = tk.Frame(self.skin_rail, bg=PANEL, height=px(52))
        header.pack(fill="x", padx=px(14), pady=(px(14), px(4)))
        header.pack_propagate(False)
        tk.Frame(header, bg=GREEN, width=max(2, px(3)),
                 height=px(22)).pack(side="left", pady=px(4))
        titles = tk.Frame(header, bg=PANEL)
        titles.pack(side="left", padx=(px(9), 0))
        tk.Label(titles, text="СКИНЫ", bg=PANEL, fg=TEXT,
                 font=sf(13, True)).pack(anchor="w")
        tk.Label(titles, text="коллекция фигур", bg=PANEL, fg=MUTED,
                 font=sf(8)).pack(anchor="w")

        bottom = tk.Frame(self.skin_rail, bg=PANEL)
        bottom.pack(side="bottom", fill="x", padx=px(12),
                    pady=(px(4), px(10)))
        self.skin_status_var = tk.StringVar(value="")
        self.skin_status_label = tk.Label(
            bottom, textvariable=self.skin_status_var, bg=PANEL, fg=MUTED,
            font=sf(8), justify="left", anchor="w",
            wraplength=card_w,
        )
        self.skin_status_label.pack(fill="x", pady=(0, px(6)))

        self.skin_import_btn = RoundedButton(
            bottom, "ИМПОРТ", self.open_import, width=card_w, height=px(36),
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=sf(9, True), radius=px(9),
        )
        self.skin_import_btn.pack()
        self.skin_editor_btn = RoundedButton(
            bottom, "РЕДАКТОР", self.open_editor, width=card_w, height=px(36),
            bg=PANEL, fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=sf(9, True), radius=px(9),
        )
        self.skin_editor_btn.pack(pady=(px(6), 0))

        wrap = tk.Frame(self.skin_rail, bg=PANEL)
        wrap.pack(fill="both", expand=True, padx=px(12))
        self.skin_canvas = tk.Canvas(wrap, bg=PANEL, highlightthickness=0,
                                     bd=0)
        self.skin_canvas.pack(fill="both", expand=True)
        self.skin_inner = tk.Frame(self.skin_canvas, bg=PANEL)
        self.skin_window = self.skin_canvas.create_window(
            (0, 0), window=self.skin_inner, anchor="nw", width=card_w,
        )
        self.skin_inner.bind("<Configure>", self._on_skin_inner_configure)
        self.skin_canvas.bind("<Configure>", self._on_skin_canvas_configure)
        for widget in (self.skin_rail, self.skin_canvas, self.skin_inner):
            self._bind_skin_wheel(widget)

        self._rebuild_skin_cards()
        self._update_skin_status()

    def _on_skin_inner_configure(self, _event=None):
        self.skin_canvas.configure(
            scrollregion=self.skin_canvas.bbox("all")
        )

    def _on_skin_canvas_configure(self, event):
        self.skin_canvas.itemconfigure(self.skin_window, width=event.width)

    def _bind_skin_wheel(self, widget):
        widget.bind("<MouseWheel>", self._on_skin_wheel)
        widget.bind("<Button-4>", self._on_skin_wheel)
        widget.bind("<Button-5>", self._on_skin_wheel)

    def _on_skin_wheel(self, event):
        if getattr(event, "num", None) in (4, 5):
            delta = -1 if event.num == 4 else 1
        else:
            delta = -1 if getattr(event, "delta", 0) > 0 else 1
        self.skin_canvas.yview_scroll(delta, "units")
        return "break"

    def _rebuild_skin_cards(self):
        if not hasattr(self, "skin_inner"):
            return
        px = self._px
        card_w = px(146)
        card_h = px(112)
        for child in self.skin_inner.winfo_children():
            child.destroy()
        active_card = None
        for skin in self.skin_manager.skins:
            card = tk.Canvas(self.skin_inner, width=card_w, height=card_h,
                             bg=PANEL, highlightthickness=0, bd=0,
                             cursor="hand2")
            card.pack(pady=(0, px(6)))
            card._skin = skin
            card._hover = False
            card.bind("<Button-1>", lambda _event, sid=skin.id: self.set_skin(sid))
            card.bind("<Enter>", lambda _event, c=card: self._skin_card_hover(c, True))
            card.bind("<Leave>", lambda _event, c=card: self._skin_card_hover(c, False))
            self._bind_skin_wheel(card)
            self._draw_skin_card(card, skin)
            if skin.id == self.skin.id:
                active_card = card

        create = tk.Canvas(self.skin_inner, width=card_w, height=card_h,
                           bg=PANEL, highlightthickness=0, bd=0,
                           cursor="hand2")
        create.pack(pady=(0, px(6)))
        create._hover = False
        create.bind("<Button-1>", lambda _event: self.open_editor())
        create.bind("<Enter>", lambda _event, c=create: self._create_card_hover(c, True))
        create.bind("<Leave>", lambda _event, c=create: self._create_card_hover(c, False))
        self._bind_skin_wheel(create)
        self._draw_create_card(create)

        self.skin_inner.update_idletasks()
        self.skin_canvas.configure(scrollregion=self.skin_canvas.bbox("all"))
        if active_card is not None:
            total = max(1, self.skin_inner.winfo_height())
            visible = max(1, self.skin_canvas.winfo_height())
            top = self.skin_canvas.canvasy(0)
            card_top = active_card.winfo_y()
            if card_top < top or card_top + active_card.winfo_height() > top + visible:
                self.skin_canvas.yview_moveto(card_top / total)

    def _skin_card_hover(self, card, hover):
        card._hover = hover
        self._draw_skin_card(card, card._skin)

    def _create_card_hover(self, card, hover):
        card._hover = hover
        self._draw_create_card(card)

    def _draw_create_card(self, card):
        px = self._px
        sf = self._sf
        card.delete("all")
        hover = getattr(card, "_hover", False)
        fill = "#33312d" if hover else "#22211f"
        round_rect(card, px(1), px(1), px(145), px(111), px(10),
                   fill=fill, outline=BORDER, width=max(1, px(1)))
        card.create_text(px(73), px(38), text="+", fill=GREEN,
                         font=sf(26, True))
        card.create_text(px(73), px(66), text="СОЗДАТЬ СКИН", fill=GREEN,
                         font=sf(9, True))
        card.create_text(px(73), px(83), text="нарисовать свой", fill=DIM,
                         font=sf(8))

    def _draw_skin_card(self, card, skin):
        px = self._px
        sf = self._sf
        card.delete("all")
        active = skin.id == self.skin.id
        hover = getattr(card, "_hover", False)
        if active:
            fill, border = "#30352a", GREEN
        elif hover:
            fill, border = "#33312d", "#5a564f"
        else:
            fill, border = CARD_BG, BORDER
        round_rect(card, px(1), px(1), px(145), px(111), px(10),
                   fill=fill, outline=border,
                   width=max(1, px(2) if active else px(1)))

        light_sq, dark_sq = skin.board
        for index, code in enumerate(SKIN_PREVIEW_CODES):
            x = px(17) + index * px(28)
            y = px(10)
            base = light_sq if index % 2 == 0 else dark_sq
            card.create_rectangle(x, y, x + px(28), y + px(28),
                                  fill=base, outline="")
            piece = code[1] if code[0] == "w" else code[1].lower()
            skin.draw(card, x + px(14), y + px(14), piece, px(26))

        name = skin.name
        if len(name) > 20:
            name = name[:19] + "…"
        card.create_text(px(10), px(68), text=name, anchor="w", fill=TEXT,
                         font=sf(10, True))
        source = skin.source
        if source == "user":
            source = "мой скин"
        elif source == "импорт":
            source = "импорт"
        elif source == "chess.com":
            source = "chess.com"
        elif source == "встроенный":
            source = "встроенный"
        card.create_text(px(10), px(88), text=source, anchor="w", fill=DIM,
                         font=sf(8))
        if active:
            card.create_oval(px(132), px(12), px(138), px(18),
                             fill=GREEN, outline="")

    def _update_skin_status(self):
        if not hasattr(self, "skin_status_var"):
            return
        if self._chesscom_pending:
            text, colour = "Загрузка Chess.com...", YELLOW
        elif self._skin_status:
            text = self._skin_status
            colour = RED if "недоступ" in text.lower() else YELLOW
        else:
            text, colour = f"Активно: {self.skin.name}", MUTED
        self.skin_status_var.set(text)
        self.skin_status_label.configure(fg=colour)

    def set_skin(self, skin_id):
        if self._promotion is not None:
            return
        skin = self.skin_manager.set_active(skin_id)
        if skin is None:
            return
        self.skin = skin
        self._skin_user_selected = True
        self._skin_status = ""
        self._rebuild_skin_cards()
        self._draw_avatar("w")
        self._draw_avatar("b")
        self.refresh()
        self._update_skin_status()
        if self.network is not None:
            self.network.publish({"kind": "profile"})

    def delete_skin(self, skin_id):
        if not self.skin_manager.delete_skin(skin_id):
            return False
        self.skin = self.skin_manager.active()
        self._rebuild_skin_cards()
        self._draw_avatar("w")
        self._draw_avatar("b")
        self.refresh()
        self._update_skin_status()
        if self.four_window is not None:
            self.four_window.refresh()
        self.toast("Скин удалён", GREEN, 2200)
        return True

    # ---------- background helpers ----------

    def _poll_tasks(self):
        try:
            while True:
                task = self._task_queue.get_nowait()
                try:
                    task()
                except Exception:
                    pass
        except queue.Empty:
            pass
        finally:
            try:
                self._poll_after = self.root.after(100, self._poll_tasks)
            except tk.TclError:
                self._poll_after = None

    def run_background(self, work, done):
        def worker():
            result = None
            error = None
            try:
                result = work()
            except Exception as exc:
                error = exc
            try:
                self._task_queue.put(lambda: done(result, error))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def import_chesscom_async(self, callback=None):
        if not HAS_PIL:
            if callback:
                callback(False, "Pillow не установлен")
            return
        if self._chesscom_pending:
            if callback:
                callback(False, "Загрузка уже идёт")
            return

        self._chesscom_pending = True
        self._skin_status = ""
        self._update_skin_status()

        def finish(_result, error):
            self._chesscom_pending = False
            if error is not None:
                self._skin_status = "Chess.com недоступен"
                self._update_skin_status()
                if callback:
                    callback(False, str(error))
                return
            _THEME_SKIN_CACHE.clear()
            self.skin_manager.reload()
            skin = self.skin_manager.get(CHESSCOM_SKIN_ID)
            if skin is not None:
                self.set_skin(skin.id)
            self._skin_status = ""
            self._update_skin_status()
            if callback:
                callback(True, "")

        self.run_background(chesscom_import, finish)

    def _maybe_auto_import_chesscom(self):
        if not HAS_PIL or self.skin_manager.has_chesscom():
            return
        state_active = self.skin_manager.state_active
        if state_active and state_active != CHESSCOM_SKIN_ID:
            return
        self.import_chesscom_async(self._auto_chesscom_done)

    def _auto_chesscom_done(self, ok, message):
        if ok:
            self.toast("Скин Chess.com загружен", GREEN, 2200)
        else:
            self._skin_status = "Chess.com недоступен"
            self._update_skin_status()
            self.toast(
                "Chess.com недоступен — импортируй набор вручную",
                YELLOW, 3200,
            )

    def _overlay_open(self):
        return bool(self._upgrader or self._settings_overlay
                    or self._import_overlay or self._editor
                    or self._network_overlay or self.four_window
                    or self._promotion is not None)

    def open_import(self):
        if self._overlay_open():
            return
        if not HAS_PIL:
            self.toast("Для скинов нужен Pillow: pip install pillow", YELLOW)
            return
        self._import_overlay = ImportOverlay(self)

    def on_import_closed(self):
        self._import_overlay = None
        self.refresh()
        if self._pending_game_over:
            self._show_game_over_if_needed()

    def open_editor(self):
        if self._overlay_open():
            return
        if not HAS_PIL:
            self.toast("Для скинов нужен Pillow: pip install pillow", YELLOW)
            return
        self._editor = EditorOverlay(self)

    def on_editor_closed(self):
        self._editor = None
        self.refresh()
        if self._pending_game_over:
            self._show_game_over_if_needed()

    def _build_player_bar(self, color):
        px = self._px
        sf = self._sf
        bar_h = self._metrics["bar_h"]
        bar = tk.Frame(self.board_col, bg=PANEL, width=self.board_px,
                       height=bar_h)
        bar.pack_propagate(False)
        accent = tk.Frame(bar, bg=BORDER, width=max(1, px(3)))
        accent.pack(side="left", fill="y")

        avatar = tk.Canvas(bar, width=px(28), height=px(28), bg=PANEL,
                           highlightthickness=0, bd=0)
        avatar.pack(side="left", padx=(px(10), px(8)))

        name = tk.Label(bar, text="Чёрные" if color == "b" else "Белые",
                        bg=PANEL, fg=MUTED, font=sf(12, True))
        name.pack(side="left")
        material = tk.Label(bar, text="", bg=PANEL, fg=MUTED,
                            font=sf(10, True))
        material.pack(side="left", padx=(px(7), 0))

        state_frame = tk.Frame(bar, bg=PANEL)
        state_frame.pack(side="right", padx=(0, px(12)))
        state_label = tk.Label(state_frame, text="", bg=PANEL, fg=GREEN,
                               font=sf(10, True))
        state_label.pack(side="right", padx=(px(6), 0))
        dot = tk.Canvas(state_frame, width=px(14), height=px(14), bg=PANEL,
                        highlightthickness=0, bd=0)
        dot.pack(side="right")

        self.player_ui[color] = {
            "bar": bar,
            "accent": accent,
            "name": name,
            "material": material,
            "dot": dot,
            "state": state_label,
            "avatar": avatar,
        }
        self._draw_avatar(color)
        return bar

    def _draw_avatar(self, color):
        ui = self.player_ui.get(color)
        if not ui:
            return
        px = self._px
        avatar = ui["avatar"]
        avatar.delete("all")
        avatar.create_oval(px(1), px(1), px(27), px(27), fill="#1b1b19",
                           outline="#3a3732", width=max(1, px(1)))
        king = "K" if color == "w" else "k"
        skin = self.skin
        if (self.network is not None and self.my_color
                and color != self.my_color and self.opponent_skin is not None):
            skin = self.opponent_skin
        skin.draw(avatar, px(14), px(14), king, px(26))

    def _build_side_panel(self):
        px = self._px
        sf = self._sf
        S = self.S
        side_w = self._metrics["side_w"]

        status_card = tk.Frame(self.side, bg=PANEL_2,
                               highlightbackground=BORDER,
                               highlightthickness=max(1, px(1)))
        status_card.pack(fill="x", padx=px(12), pady=(px(14), px(10)))
        self.status_accent = tk.Frame(status_card, bg=GREEN,
                                      width=max(1, px(3)))
        self.status_accent.pack(side="left", fill="y")
        status_inner = tk.Frame(status_card, bg=PANEL_2)
        status_inner.pack(side="left", fill="both", expand=True,
                          padx=px(12), pady=px(10))
        tk.Label(status_inner, text="СТАТУС", bg=PANEL_2, fg=MUTED,
                 font=sf(8, True)).pack(anchor="w")
        status_wrap = max(100, side_w - px(80))
        tk.Label(status_inner, textvariable=self.status_var, bg=PANEL_2,
                 fg=TEXT, font=sf(13, True), justify="left",
                 wraplength=status_wrap, anchor="w").pack(
            anchor="w", pady=(px(3), 0))
        tk.Label(status_inner, textvariable=self.status_sub_var,
                 bg=PANEL_2, fg=MUTED, font=sf(9), justify="left",
                 wraplength=status_wrap, anchor="w").pack(
            anchor="w", pady=(px(3), 0))

        self.time_stop_frame = tk.Frame(status_inner, bg=PANEL_2)
        self.time_stop_head = tk.Frame(self.time_stop_frame, bg=PANEL_2)
        self.time_stop_head.pack(fill="x", pady=(px(6), px(2)))
        self.time_stop_label = tk.Label(
            self.time_stop_head, text="ТАЙМ-СТОП", bg=PANEL_2,
            fg=YELLOW, font=sf(8, True),
        )
        self.time_stop_label.pack(side="left")
        self.time_stop_state = tk.Label(
            self.time_stop_head, text="", bg=PANEL_2, fg=MUTED,
            font=sf(8, True),
        )
        self.time_stop_state.pack(side="right")
        self.time_stop_btn = RoundedButton(
            self.time_stop_frame, "ОСТАНОВИТЬ ВРЕМЯ",
            self.activate_time_stop,
            width=max(120, side_w - px(76)), height=px(28),
            bg=PANEL_2, fill=YELLOW, hover=YELLOW_HOVER,
            fg="#161400", font=sf(8, True), radius=px(7),
            disabled_fill="#2a2820", disabled_fg="#6b6658",
        )
        self.time_stop_btn.pack(fill="x")
        if getattr(self.game, "time_stop_enabled", False):
            self.time_stop_frame.pack(fill="x")

        up_card = tk.Frame(self.side, bg="#131313",
                           highlightbackground="#2b2a27",
                           highlightthickness=max(1, px(1)))
        up_card.pack(fill="x", padx=px(12), pady=(0, px(10)))
        up_inner = tk.Frame(up_card, bg="#131313")
        up_inner.pack(fill="both", expand=True, padx=px(14), pady=px(12))

        up_head = tk.Frame(up_inner, bg="#131313")
        up_head.pack(fill="x")
        chev = tk.Canvas(up_head, width=px(22), height=px(22), bg="#131313",
                         highlightthickness=0, bd=0)
        chev.pack(side="left")
        draw_chevrons(chev, px(11), px(11), px(7), px(5), max(1, px(4)),
                      YELLOW, ORANGE)
        tk.Label(up_head, text="UPGRADER", bg="#131313", fg=YELLOW,
                 font=sf(10, True)).pack(side="left", padx=(px(6), 0))
        tk.Label(up_head, text="РЕЖИМ", bg="#131313", fg="#6e6a63",
                 font=sf(8, True)).pack(side="right")

        tk.Label(
            up_inner,
            text="Обменяй фигуру на новую.\nШанс зависит от ставки и цели.",
            bg="#131313", fg=MUTED, font=sf(9),
            justify="left", anchor="w",
        ).pack(anchor="w", pady=(px(6), px(8)))

        button_w = max(120, side_w - px(52))
        self.upgrade_btn = RoundedButton(
            up_inner, "ОТКРЫТЬ АПГРЕЙДЕР", self.open_upgrader,
            width=button_w, height=px(42), bg="#131313",
            fill=YELLOW, hover=YELLOW_HOVER, fg="#161400",
            font=sf(10, True), radius=px(10),
            disabled_fill="#2a2820", disabled_fg="#6b6658",
        )
        self.upgrade_btn.pack(pady=(0, px(6)))

        self.upgrade_state_label = tk.Label(
            up_inner, text="", bg="#131313", fg=MUTED,
            font=sf(9),
        )
        self.upgrade_state_label.pack(anchor="w")
        # Both sides are shown so that after your capture the panel still
        # proves that your cooldown went down, even though the turn passed.
        side_text_wrap = max(100, side_w - px(28))
        self.cooldown_label = tk.Label(
            up_inner, text="", bg="#131313", fg="#777369",
            font=sf(8), justify="left", anchor="w",
            wraplength=side_text_wrap,
        )
        self.cooldown_label.pack(fill="x", pady=(px(2), 0))
        self.chances_summary_label = tk.Label(
            up_inner, text="", bg="#131313", fg="#777369",
            font=sf(8), justify="left", anchor="w",
            wraplength=side_text_wrap,
        )
        self.chances_summary_label.pack(fill="x", pady=(px(3), 0))

        tk.Frame(self.side, bg=BORDER, height=max(1, px(1))).pack(
            fill="x", padx=px(16), pady=(px(2), px(10))
        )
        tk.Label(self.side, text="ПРАВИЛА", bg=PANEL, fg=TEXT,
                 font=sf(10, True)).pack(anchor="w", padx=px(16),
                                          pady=(0, px(4)))
        tk.Label(self.side, textvariable=self.rules_var, bg=PANEL, fg=MUTED,
                 font=sf(9), justify="left", anchor="w",
                 wraplength=max(100, side_w - px(32))).pack(
            fill="x", padx=px(16))
        tk.Label(self.side,
                 text="Чем дороже фигура в ставке, тем выше шанс.",
                 bg=PANEL, fg="#6f6a63", font=sf(9),
                 justify="left", anchor="w",
                 wraplength=max(100, side_w - px(32))).pack(
            fill="x", padx=px(16), pady=(px(10), 0))

        footer = tk.Frame(self.side, bg=PANEL)
        footer.pack(side="bottom", fill="x", padx=px(16),
                    pady=(0, px(12)))
        tk.Label(footer, text="Перетащи фигуру или выбери клетку хода.\nF11 — полный экран.",
                 bg=PANEL, fg="#85817b", font=sf(8),
                 justify="left", anchor="w").pack(side="bottom",
                                                  anchor="w", pady=(px(8), 0))
        RoundedButton(
            footer, "НОВАЯ ПАРТИЯ", self.restart_game,
            width=max(160, side_w - px(32)), height=px(40),
            bg=PANEL, fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=sf(10, True), radius=px(8),
        ).pack()

    # ---------- bindings ----------

    def _bind_board_events(self):
        self.canvas.bind("<ButtonPress-1>", self._on_board_click)
        self.canvas.bind("<B1-Motion>", self._on_board_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_board_release)
        self.canvas.bind("<Motion>", self._on_board_motion)
        self.canvas.bind("<Leave>", self._on_board_leave)

    def _bind_events(self):
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")
        self.root.bind("<Configure>", self._on_root_configure, add="+")
        self.root.bind("<F11>", lambda _event: self.toggle_fullscreen())
        promotion_keys = (
            ("q", "Q"), ("r", "R"), ("b", "B"), ("n", "N"),
            ("Cyrillic_short_i", "Q"), ("Cyrillic_ka", "R"),
            ("Cyrillic_i", "B"), ("Cyrillic_te", "N"),
        )
        for symbol, kind in promotion_keys:
            try:
                self.root.bind(
                    f"<KeyPress-{symbol}>",
                    lambda _event, k=kind: self._promotion_key(k),
                )
            except tk.TclError:
                pass

    def _on_board_click(self, event):
        if self._animating or self.game.game_over or self._overlay_open():
            return
        if self.network is not None and self.my_color != self.game.turn:
            self.toast("Сейчас ход соперника", YELLOW, 1200)
            return
        c = max(0, min(7, int(event.x // self.cell)))
        r = max(0, min(7, int(event.y // self.cell)))
        piece = self.game.board[r][c]

        if self.selected is None:
            if side_of(piece) == self.game.turn:
                self.selected = (r, c)
                self._begin_drag(event, r, c)
                self.refresh()
            return

        if side_of(piece) == self.game.turn:
            self.selected = (r, c)
            self._begin_drag(event, r, c)
            self.refresh()
            return

        sr, sc = self.selected
        available = [
            move for move in self.game.legal_moves()
            if move[0] == sr and move[1] == sc
            and move[2] == r and move[3] == c
        ]
        if not available:
            self.selected = None
            self.refresh()
            return

        self._execute_move(available[0])

    def _blocked(self):
        a = self.app
        return bool(a._upgrader or a._settings_overlay or a._import_overlay
                    or a._editor or a._network_overlay
                    or a._promotion is not None)

    def _drag_style(self):
        pack = getattr(self.settings, "animation_pack", "chesscom")
        if pack == "duolingo":
            return 1.18, 210, "back"
        if pack == "park":
            return 1.24, 160, "quad"
        return 1.10, 120, "cubic"

    def _cancel_drag_anim(self):
        for attr in ("_drag_pick_after", "_drag_return_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _begin_drag(self, event, r, c):
        self._cancel_drag_anim()
        self._drag_origin = (event.x, event.y)
        self._drag_cell = (r, c)
        self._drag_active = False
        self._drag_hide = set()
        self._drag_scale = 1.0
        self._drag_pos = (event.x, event.y)

    def _cancel_drag(self, redraw=True):
        self._cancel_drag_anim()
        try:
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
        except (AttributeError, tk.TclError):
            pass
        had = self._drag_active
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_scale = 1.0
        self._drag_pos = None
        self._set_cursor("")
        if redraw and had:
            self.refresh()

    def _drag_ghost(self, x, y, scale=None):
        if self._drag_cell is None:
            return
        r, c = self._drag_cell
        piece = self.game.board[r][c]
        if piece == ".":
            return
        if scale is None:
            scale = self._drag_scale
        base = max(8, int(round(self.skin.board_piece_size * self.S)))
        size = max(6, int(round(base * scale)))
        self.canvas.delete("drag_shadow")
        self.canvas.delete("drag_piece")
        sw = max(6.0, size * 0.78)
        sh = max(3.0, size * 0.30)
        sy = y + size * 0.31
        for k, stipple in ((1.00, "gray12"), (0.70, "gray25"),
                           (0.42, "gray50")):
            self.canvas.create_oval(
                x - sw * k / 2, sy - sh * k / 2,
                x + sw * k / 2, sy + sh * k / 2,
                fill="#000000", outline="", stipple=stipple,
                tags=("drag_shadow",),
            )
        self.skin.draw(self.canvas, x, y, piece, size,
                       tags=("drag_piece",))
        self.canvas.tag_raise("drag_piece")

    def _start_drag_pickup(self):
        if not getattr(self.settings, "animations_enabled", True):
            self._drag_scale = 1.0
            return
        if self._drag_pick_after is not None:
            return
        target, duration, easing = self._drag_style()
        frames = max(1, int(duration / 16))
        step = [0]

        def tick():
            self._drag_pick_after = None
            if self._drag_origin is None or not self._drag_active:
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            self._drag_scale = 1.0 + (target - 1.0) * self._ease(t, easing)
            if self._drag_pos is not None:
                self._drag_ghost(*self._drag_pos)
            if t < 1.0:
                self._drag_pick_after = self.root.after(16, tick)

        self._drag_pick_after = self.root.after(0, tick)

    def _on_board_drag(self, event):
        if self._drag_origin is None or self._animating:
            return
        if self.game.game_over or self._overlay_open():
            self._cancel_drag()
            return
        dx = event.x - self._drag_origin[0]
        dy = event.y - self._drag_origin[1]
        if not self._drag_active:
            if dx * dx + dy * dy < 36:
                return
            self._drag_active = True
            self._drag_scale = 1.0
            self._drag_hide = {self._drag_cell}
            self.refresh()
            self._start_drag_pickup()
        r, c = self._drag_cell
        piece = self.game.board[r][c]
        if piece == ".":
            return
        self._drag_pos = (event.x, event.y)
        if self._drag_pick_after is None:
            self._drag_ghost(event.x, event.y)
        self._set_cursor("fleur")

    def _on_board_release(self, event):
        if self._drag_origin is None:
            return
        active = self._drag_active
        origin = self._drag_cell
        drop = (event.x, event.y)
        scale = self._drag_scale
        self._cancel_drag_anim()
        try:
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
        except (AttributeError, tk.TclError):
            pass
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_pos = None
        self._set_cursor("")
        if not active or origin is None or self.selected is None:
            return
        c = max(0, min(7, int(event.x // self.cell)))
        r = max(0, min(7, int(event.y // self.cell)))
        available = [
            move for move in self.game.legal_moves()
            if move[0] == origin[0] and move[1] == origin[1]
            and move[2] == r and move[3] == c
        ]
        if available:
            self._pending_drop = (drop[0], drop[1], scale)
            self._execute_move(available[0])
            return
        if (self.settings.animations_enabled
                and getattr(self.settings, "animation_ms", 0) > 0):
            self._animate_drag_return(origin, drop, scale)
        else:
            self.refresh()

    def _animate_drag_return(self, cell, from_pos, scale):
        r, c = cell
        piece = self.game.board[r][c]
        if piece == ".":
            self.refresh()
            return
        pack = getattr(self.settings, "animation_pack", "chesscom")
        if pack == "duolingo":
            duration, easing = 230, "back"
        elif pack == "park":
            duration, easing = 170, "quad"
        else:
            duration, easing = 160, "cubic"
        frames = max(1, int(duration / 16))
        step = [0]
        x0, y0 = from_pos
        x1 = c * self.cell + self.cell / 2
        y1 = r * self.cell + self.cell / 2
        self._drag_cell = cell
        self._drag_hide = {cell}
        self._animating = True
        self.refresh()

        def tick():
            self._drag_return_after = None
            try:
                if not self.canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            eased = self._ease(t, easing)
            now = 1.0 + (scale - 1.0) * (1.0 - eased)
            self._drag_ghost(x0 + (x1 - x0) * eased,
                             y0 + (y1 - y0) * eased, max(0.75, now))
            if t < 1.0:
                self._drag_return_after = self.root.after(16, tick)
                return
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
            self._drag_cell = None
            self._drag_hide = set()
            self._drag_scale = 1.0
            self._animating = False
            self.refresh()

        self._drag_return_after = self.root.after(0, tick)

    def _on_board_motion(self, event):
        if self._drag_active:
            self._set_cursor("fleur")
            return
        if self._animating or self.game.game_over or self._overlay_open():
            self._set_cursor("")
            return
        c = max(0, min(7, int(event.x // self.cell)))
        r = max(0, min(7, int(event.y // self.cell)))
        clickable = side_of(self.game.board[r][c]) == self.game.turn
        if not clickable and (r, c) in self._destinations:
            clickable = True
        self._set_cursor("hand2" if clickable else "")

    def _on_board_leave(self, _event):
        if self._drag_origin is not None:
            self._cancel_drag()
        else:
            self._set_cursor("")

    def _set_cursor(self, cursor):
        if cursor != self._cursor:
            self._cursor = cursor
            self.canvas.configure(cursor=cursor)

    def _on_root_destroy(self, event):
        if event.widget is not self.root:
            return
        for attr in ("_poll_after", "_auto_after", "_toast_after",
                     "_resize_after", "_zoom_after",
                     "_drag_pick_after", "_drag_return_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _on_escape(self, _event):
        if self._drag_origin is not None:
            self._cancel_drag()
            return
        if self._promotion is not None:
            self._cancel_promotion()
        elif self._editor:
            self._editor.close()
        elif self._import_overlay:
            self._import_overlay.close()
        elif self._network_overlay:
            self._network_overlay.close()
        elif self._upgrader:
            self._upgrader.close()
        elif self._settings_overlay:
            self._settings_overlay.close()
        elif self.four_window:
            self.four_window.close()
        elif self._banner:
            self._dismiss_banner()
        elif self._is_fullscreen:
            self.toggle_fullscreen()

    # ---------- moves ----------

    def _execute_move(self, move):
        g = self.game
        if self.network is not None and self.my_color != g.turn:
            self._pending_drop = None
            return
        mover = g.turn
        cooldown_before = g.cooldown[mover]
        if self.settings.failed_capture_enabled and g.is_capture(move):
            if random.random() * 100.0 < self.settings.failed_capture_chance:
                r, c = move[0], move[1]
                if g.fail_capture(move):
                    self._pending_drop = None
                    self.selected = None
                    self.refresh()
                    self.sound.play("capture")
                    self._flash_explosion(r, c)
                    side = "Белые" if mover == "w" else "Чёрные"
                    if cooldown_before > 0:
                        left = g.cooldown[mover]
                        suffix = "апгрейдер готов" if left == 0 else (
                            f"осталось {left} "
                            f"{plural(left, 'ход', 'хода', 'ходов')}"
                        )
                        self.toast(
                            f"{side}: взятие сорвалось, но ход засчитан — {suffix}",
                            RED, 2800,
                        )
                    else:
                        self.toast("Взятие сорвалось — фигура разлетелась", RED)
                    self.broadcast_network_state(
                        g.to_state(),
                        {"color": mover, "captured": False,
                         "failed_capture": True},
                    )
                    self._schedule_game_over(760)
                    return

        self._perform_move(move)

    def _perform_move(self, move, promotion=None):
        r, c, nr, nc, _ = move
        piece = self.game.board[r][c]
        if piece.upper() == "P" and nr in (0, 7) and promotion is None:
            self._show_promotion(move)
            return

        use_anim = (self.settings.animations_enabled
                    and getattr(self.settings, "animation_ms", 0) > 0)
        if use_anim:
            self._perform_move_animated(move, promotion)
            return

        self._pending_drop = None
        mover = self.game.turn
        stop_before = self.game.time_stop_active
        cooldown_before = self.game.cooldown[mover]
        self._last_move_meta = move
        info = self.game.make_move(move, promotion=promotion or "Q")
        self._cancel_promotion(redraw=False)
        self.selected = None
        self.refresh()
        self.broadcast_network_state(self.game.to_state(), info)
        self._play_move_sound(info)
        self._finish_move_ui(info, mover, cooldown_before)
        if (stop_before and not self.game.time_stop_active
                and not self.game.game_over):
            self.toast("Время снова идёт", YELLOW, 1400)

    def _finish_move_ui(self, info, mover, cooldown_before):
        r, c, nr, nc, _ = self._last_move_meta \
            if hasattr(self, "_last_move_meta") else (0, 0, 0, 0, None)
        if info.get("promoted"):
            self._flash_sparkle(nr, nc, YELLOW)
            kind = info.get("promotion") or "Q"
            self.toast(PROMOTION_TOAST.get(kind, "Пешка стала ферзём"),
                       GREEN, 2200)
        elif info.get("captured") and cooldown_before > 0:
            # A capture is a normal move: make that visible, because after
            # the turn passes the panel shows the opponent's cooldown.
            left = self.game.cooldown[mover]
            side = "Белые" if mover == "w" else "Чёрные"
            suffix = "апгрейдер готов" if left == 0 else (
                f"осталось {left} "
                f"{plural(left, 'ход', 'хода', 'ходов')}"
            )
            self.toast(f"{side}: взятие засчитано — {suffix}", GREEN, 2200)

        if self.game.game_over:
            self._schedule_game_over(900 if info.get("promoted") else 520)

    def _play_move_sound(self, info):
        if info.get("promoted"):
            self.sound.play("promote")
        elif info.get("castle"):
            self.sound.play("castle")
        elif info.get("captured"):
            self.sound.play("capture")
        else:
            self.sound.play("move")
        if self.game.game_over:
            perspective = self.my_color
            if perspective:
                if self.game.winner == perspective:
                    self.sound.play("win")
                elif self.game.result == "draw":
                    self.sound.play("draw")
                else:
                    self.sound.play("lose")
            elif self.game.winner:
                self.sound.play("win")
            elif self.game.result:
                self.sound.play("draw")
        elif self.game.check:
            self.sound.play("check")

    def _animation_params(self):
        pack = getattr(self.settings, "animation_pack", "chesscom")
        if pack == "duolingo":
            return 230, "back"
        if pack == "park":
            return 200, "quad"
        return 150, "cubic"

    @staticmethod
    def _ease(t, style):
        if style == "back":
            u = t - 1.0
            return 1.0 + 2.7 * u ** 3 + 1.7 * u ** 2
        if style == "quad":
            return 1.0 - (1.0 - t) ** 2
        return 1.0 - (1.0 - t) ** 3

    def _perform_move_animated(self, move, promotion=None):
        drop = self._pending_drop
        self._pending_drop = None
        stop_before = self.game.time_stop_active
        r, c, nr, nc, special = move
        piece = self.game.board[r][c]
        target = self.game.board[nr][nc]
        captured = target != "." or special == "ep"
        captured_square = None
        if captured:
            if special == "ep":
                captured_square = self.game.en_passant_capture
                if captured_square is None:
                    dr, dc = self.game._pawn_dir(piece[0])
                    captured_square = (nr - dr, nc - dc)
            else:
                captured_square = (nr, nc)
        mover = self.game.turn
        cooldown_before = self.game.cooldown[mover]
        self._last_move_meta = move
        self._anim_hide = {(nr, nc)}
        if captured_square is not None:
            self._anim_hide.add(captured_square)
        captured_piece = (self.game.board[captured_square[0]][captured_square[1]]
                          if captured_square is not None else None)
        rook_move = None
        if special == "castle":
            if nc == 6:
                rook_move = ((r, 7), (r, 5))
            else:
                rook_move = ((r, 0), (r, 3))
            self._anim_hide.add(rook_move[1])
        info = self.game.make_move(move, promotion=promotion or "Q")
        self._cancel_promotion(redraw=False)
        self.selected = None
        self._animating = True
        self.refresh()
        self.broadcast_network_state(self.game.to_state(), info)

        cell = self.cell
        anim_skin = self.skin
        if (self.network is not None and self.my_color
                and self.opponent_skin is not None):
            side = "w" if piece.isupper() else "b"
            if side != self.my_color:
                anim_skin = self.opponent_skin
        size = max(8, int(round(anim_skin.board_piece_size * self.S)))
        start_scale = 1.0
        if drop is not None and len(drop) >= 2:
            x0, y0 = drop[0], drop[1]
            if len(drop) > 2:
                start_scale = max(1.0, float(drop[2]))
        else:
            x0 = c * cell + cell / 2
            y0 = r * cell + cell / 2
        x1 = nc * cell + cell / 2
        y1 = nr * cell + cell / 2
        shadow_w = size * 0.66 if drop is not None else 0.0
        shadow_h = size * 0.24 if drop is not None else 0.0
        if drop is not None:
            sy = y0 + size * 0.33
            self.canvas.create_oval(
                x0 - shadow_w / 2, sy - shadow_h / 2,
                x0 + shadow_w / 2, sy + shadow_h / 2,
                fill="#000000", outline="", stipple="gray12",
                tags=("anim_shadow",),
            )
        if captured_square is not None and captured_piece not in (None, "."):
            victim = captured_piece
            if victim != ".":
                victim_skin = self.skin
                side = "w" if victim.isupper() else "b"
                if (self.network is not None and self.my_color
                        and side != self.my_color
                        and self.opponent_skin is not None):
                    victim_skin = self.opponent_skin
                victim_size = max(
                    8, int(round(victim_skin.board_piece_size * self.S))
                )
                victim_skin.draw(
                    self.canvas,
                    captured_square[1] * cell + cell / 2,
                    captured_square[0] * cell + cell / 2,
                    victim, victim_size, tags=("anim_victim",),
                )
        anim_skin.draw(self.canvas, x0, y0, piece,
                       max(6, int(round(size * start_scale))),
                       tags=("anim_piece",))
        if rook_move is not None:
            (rr, rc), (rnr, rnc) = rook_move
            rook_piece = "R" if piece.isupper() else "r"
            anim_skin.draw(self.canvas, rc * cell + cell / 2,
                           rr * cell + cell / 2, rook_piece, size,
                           tags=("anim_rook",))
        duration, easing = self._animation_params()
        frames = max(1, int(duration / 16))
        step = [0]

        def tick():
            try:
                if not self.canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            eased = self._ease(t, easing)
            px = x0 + (x1 - x0) * eased
            py = y0 + (y1 - y0) * eased
            if drop is not None:
                sy = py + size * 0.33
                self.canvas.coords(
                    "anim_shadow", px - shadow_w / 2, sy - shadow_h / 2,
                    px + shadow_w / 2, sy + shadow_h / 2,
                )
            if abs(start_scale - 1.0) > 0.001:
                now = 1.0 + (start_scale - 1.0) * (1.0 - eased)
                self.canvas.delete("anim_piece")
                anim_skin.draw(
                    self.canvas, px, py, piece,
                    max(6, int(round(size * max(0.75, now)))),
                    tags=("anim_piece",),
                )
            else:
                self.canvas.coords("anim_piece", px, py)
            if rook_move is not None:
                (rr, rc), (rnr, rnc) = rook_move
                rx0 = rc * cell + cell / 2
                ry0 = rr * cell + cell / 2
                rx1 = rnc * cell + cell / 2
                ry1 = rnr * cell + cell / 2
                self.canvas.coords(
                    "anim_rook", rx0 + (rx1 - rx0) * eased,
                    ry0 + (ry1 - ry0) * eased,
                )
            if t < 1.0:
                self.root.after(16, tick)
                return
            self.canvas.delete("anim_piece")
            self.canvas.delete("anim_rook")
            self.canvas.delete("anim_victim")
            self.canvas.delete("anim_shadow")
            self._animating = False
            self._anim_hide = set()
            self.refresh()
            if (info.get("captured") and self.settings.animation_pack
                    in ("duolingo", "park")):
                colour = (GREEN if self.settings.animation_pack == "duolingo"
                          else "#c9965b")
                self._flash_sparkle(nr, nc, colour)
            self._play_move_sound(info)
            self._finish_move_ui(info, mover, cooldown_before)
            if (stop_before and not self.game.time_stop_active
                    and not self.game.game_over):
                self.toast("Время снова идёт", YELLOW, 1400)

        self.root.after(16, tick)

    # ---------- promotion ----------

    def _show_promotion(self, move):
        if self._promotion is not None:
            return
        self._promotion = move
        self._promotion_visible = True
        self.draw_board()
        self._build_promotion_card()

    def _build_promotion_card(self):
        px = self._px
        sf = self._sf
        color = self.game.turn
        card = tk.Frame(self.board_wrap, bg=PANEL_2,
                        highlightbackground=BORDER,
                        highlightthickness=max(1, px(1)))
        card.place(relx=0.5, rely=0.5, anchor="center",
                   width=px(460), height=px(236))
        card.lift()
        self._promotion_card = card

        header = tk.Frame(card, bg=PANEL_2)
        header.pack(fill="x", padx=px(16), pady=(px(12), 0))
        tk.Label(header, text="ВЫБЕРИ ФИГУРУ", bg=PANEL_2, fg=TEXT,
                 font=sf(14, True)).pack(side="left")
        RoundedButton(
            header, "×", self._cancel_promotion,
            width=px(28), height=px(28),
            bg=PANEL_2, fill="#33312d", hover="#45423e", fg=TEXT,
            font=sf(15), radius=px(8),
        ).pack(side="right")
        tk.Label(card, text="Пешка дошла до последней горизонтали",
                 bg=PANEL_2, fg=MUTED, font=sf(9)).pack(
            anchor="w", padx=px(17), pady=(px(2), px(6)))

        row = tk.Frame(card, bg=PANEL_2)
        row.pack()
        for kind in ("Q", "R", "B", "N"):
            btn = tk.Canvas(row, width=px(88), height=px(124), bg=PANEL_2,
                            highlightthickness=0, bd=0, cursor="hand2")
            btn.pack(side="left", padx=px(4))
            btn._kind = kind
            btn._color = color
            btn._hover = False
            self._draw_promotion_button(btn)
            btn.bind("<Button-1>",
                     lambda _event, k=kind: self._choose_promotion(k))
            btn.bind("<Enter>",
                     lambda _event, b=btn: self._promotion_hover(b, True))
            btn.bind("<Leave>",
                     lambda _event, b=btn: self._promotion_hover(b, False))

        bottom = tk.Frame(card, bg=PANEL_2)
        bottom.pack(fill="x", padx=px(16), pady=(px(4), px(10)))
        tk.Label(bottom, text="Можно отменить и выбрать другой ход",
                 bg=PANEL_2, fg=DIM, font=sf(8)).pack(side="left")
        RoundedButton(
            bottom, "ОТМЕНА", self._cancel_promotion,
            width=px(104), height=px(30), bg=PANEL_2,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=sf(8, True), radius=px(8),
        ).pack(side="right")

    def _draw_promotion_button(self, btn):
        px = self._px
        sf = self._sf
        kind = btn._kind
        color = btn._color
        btn.delete("all")
        hover = getattr(btn, "_hover", False)
        round_rect(btn, px(1), px(1), px(87), px(123), px(10),
                   fill=CARD_BG,
                   outline=YELLOW if hover else BORDER,
                   width=max(1, px(2) if hover else px(1)))
        piece = kind if color == "w" else kind.lower()
        self.skin.draw(btn, px(44), px(52), piece, px(64))
        btn.create_text(px(44), px(100), text=PIECE_NAMES[kind], fill=TEXT,
                        font=sf(9, True))
        btn.create_text(px(44), px(115), text=f"клавиша {kind}", fill=DIM,
                        font=sf(7))

    def _promotion_hover(self, btn, hover):
        btn._hover = hover
        self._draw_promotion_button(btn)

    def _choose_promotion(self, kind):
        if self._promotion is None:
            return
        move = self._promotion
        self._cancel_promotion(redraw=False, keep_drop=True)
        self._perform_move(move, promotion=kind)

    def _cancel_promotion(self, redraw=True, keep_drop=False):
        if not keep_drop:
            self._pending_drop = None
        if self._promotion_card is not None:
            try:
                self._promotion_card.destroy()
            except tk.TclError:
                pass
            self._promotion_card = None
        was_visible = self._promotion_visible
        self._promotion = None
        self._promotion_visible = False
        if redraw and was_visible:
            self.draw_board()

    def _promotion_key(self, kind):
        if self._promotion is not None:
            self._choose_promotion(kind)

    # ---------- refresh ----------

    def refresh(self):
        self.draw_board()
        self._update_status_texts()
        self._update_player_bars()
        self._update_upgrader_card()

    def draw_board(self):
        c = self.canvas
        c.delete("board")
        dim = self._banner_visible or self._promotion_visible
        px = self._px
        sf = self._sf
        S = self.S
        cell = self.cell

        check_square = None
        if self.game.check:
            check_square = find_king(self.game.board, self.game.turn)

        self._destinations = set()
        if self.selected is not None and not self.game.game_over:
            for move in self.game.legal_moves():
                if move[0] == self.selected[0] and move[1] == self.selected[1]:
                    self._destinations.add((move[2], move[3]))

        light_sq, dark_sq = self.skin.board
        for r in range(8):
            for cc in range(8):
                x = cc * cell
                y = r * cell
                original = light_sq if (r + cc) % 2 == 0 else dark_sq
                base = blend(original, "#12110f", 0.52) if dim else original
                fill = base

                if (r, cc) in self.game.last_move:
                    fill = blend(fill, LAST_MOVE, 0.30 if dim else 0.45)
                if self.selected == (r, cc):
                    fill = blend(fill, SELECTED, 0.38 if dim else 0.55)
                if check_square == (r, cc):
                    fill = blend(fill, CHECK_RED, 0.46 if dim else 0.62)

                c.create_rectangle(x, y, x + cell, y + cell,
                                   fill=fill, outline=fill, tags=("board",))

                if self.settings.show_coords:
                    coord_color = blend(
                        base, "#f0f0e0" if original == dark_sq else "#1a1a14",
                        0.45,
                    )
                    if cc == 0:
                        c.create_text(x + px(4), y + px(3), text=str(8 - r),
                                      anchor="nw", fill=coord_color,
                                      font=sf(9, True), tags=("board",))
                    if r == 7:
                        c.create_text(x + cell - px(4), y + cell - px(3),
                                      text="abcdefgh"[cc], anchor="se",
                                      fill=coord_color, font=sf(9, True),
                                      tags=("board",))

                piece = self.game.board[r][cc]
                if (piece != "." and (r, cc) not in self._anim_hide
                        and (r, cc) not in self._drag_hide):
                    piece_skin = self.skin
                    if (self.network is not None and self.my_color
                            and self.opponent_skin is not None):
                        side = "w" if piece.isupper() else "b"
                        if side != self.my_color:
                            piece_skin = self.opponent_skin
                    piece_size = max(
                        8, int(round(piece_skin.board_piece_size * S))
                    )
                    piece_skin.draw(
                        c, x + cell / 2, y + cell / 2, piece,
                        piece_size, tags=("board",), dim=dim,
                    )

                if self.settings.show_hints and (r, cc) in self._destinations:
                    if piece == ".":
                        radius = max(3, px(10))
                        c.create_oval(
                            x + cell / 2 - radius, y + cell / 2 - radius,
                            x + cell / 2 + radius, y + cell / 2 + radius,
                            fill=blend(fill, "#000000", 0.18),
                            outline="", tags=("board",),
                        )
                    else:
                        inset = px(5)
                        c.create_oval(
                            x + inset, y + inset,
                            x + cell - inset, y + cell - inset,
                            outline=blend(fill, "#000000", 0.22),
                            width=max(1, px(5)), tags=("board",),
                        )

        if c.find_withtag("fx"):
            c.tag_raise("fx")

    def _update_status_texts(self):
        if self.game.game_over:
            title, sub = self._result_text()
            self.status_var.set(title)
            self.status_sub_var.set(sub)
            self.status_accent.configure(
                bg=GREEN if self.game.result == "checkmate" else YELLOW
            )
        else:
            player = "Белые" if self.game.turn == "w" else "Чёрные"
            if self.game.time_stop_active is not None:
                text = f"ТАЙМ-СТОП · {player} ходят"
            else:
                text = f"{player} ходят"
            if self.game.check:
                text += " — ШАХ!"
            self.status_var.set(text)

            if not self.settings.upgrader_enabled:
                sub = "Режим Upgrader отключён в настройках."
            else:
                cd = self.game.cooldown[self.game.turn]
                if cd > 0:
                    sub = (f"Апгрейдер: перезарядка {cd} "
                           f"{plural(cd, 'ход', 'хода', 'ходов')}.")
                elif not self.game.upgradable_squares():
                    sub = "Нет фигур, доступных для ставки."
                else:
                    sub = "Апгрейдер готов."
            if self.game.time_stop_active is not None:
                left = self.game.time_stop_left
                sub = (f"Осталось {left} "
                       f"{plural(left, 'ход', 'хода', 'ходов')} подряд.")
            self.status_sub_var.set(sub)
            if self.game.time_stop_active is not None:
                self.status_accent.configure(bg=YELLOW)
            else:
                self.status_accent.configure(
                    bg=RED if self.game.check else GREEN
                )
        self.rules_var.set(self._rules_text())
        self._update_time_stop_ui()

    def _update_time_stop_ui(self):
        frame = getattr(self, "time_stop_frame", None)
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
        except tk.TclError:
            return
        enabled = bool(getattr(self.game, "time_stop_enabled", False))
        if not enabled:
            if frame.winfo_ismapped():
                frame.pack_forget()
            return
        if not frame.winfo_ismapped():
            frame.pack(fill="x")

        if self.game.game_over:
            self.time_stop_label.configure(text="ТАЙМ-СТОП", fg=MUTED)
            self.time_stop_state.configure(text="партия окончена", fg=DIM)
            self.time_stop_btn.set_disabled_colors("#2a2820", "#6b6658")
            self.time_stop_btn.set_text("ПАРТИЯ ОКОНЧЕНА")
            self.time_stop_btn.set_enabled(False)
            return

        if self.game.time_stop_active is not None:
            left = self.game.time_stop_left
            self.time_stop_label.configure(text="ВРЕМЯ ОСТАНОВЛЕНО",
                                           fg=YELLOW)
            self.time_stop_state.configure(
                text=f"осталось {left}", fg=YELLOW)
            self.time_stop_btn.set_disabled_colors("#4a3a16", YELLOW)
            self.time_stop_btn.set_text("ТАЙМ-СТОП АКТИВЕН")
            self.time_stop_btn.set_enabled(False)
            return

        color = self.game.turn
        charge = max(0, int(self.game.time_stop_charge.get(color, 0)))
        moves = self.game.time_stop_moves(color)
        mine = self.network is None or self.my_color == color
        prefix = "" if mine else "соперник · "
        self.time_stop_btn.set_disabled_colors("#2a2820", "#6b6658")
        if moves:
            self.time_stop_label.configure(text="ТАЙМ-СТОП ГОТОВ",
                                           fg=YELLOW)
            self.time_stop_state.configure(
                text=f"{prefix}{moves} "
                     f"{plural(moves, 'ход', 'хода', 'ходов')}",
                fg=GREEN if mine else MUTED,
            )
            self.time_stop_btn.set_text("ОСТАНОВИТЬ ВРЕМЯ")
            self.time_stop_btn.set_enabled(
                mine and self.game.time_stop_available(color)
            )
        else:
            self.time_stop_label.configure(text="ТАЙМ-СТОП", fg=YELLOW)
            self.time_stop_state.configure(
                text=f"{prefix}заряд {charge}/4", fg=MUTED)
            self.time_stop_btn.set_text(f"ЗАРЯД {charge}/4")
            self.time_stop_btn.set_enabled(False)

    def _result_text(self):
        if self.game.result == "checkmate":
            winner = "белые" if self.game.winner == "w" else "чёрные"
            return "МАТ", f"Победили {winner}."
        if self.game.result == "stalemate":
            return "ПАТ", "Ничья: у соперника нет ходов."
        if self.game.result == "fifty":
            return "НИЧЬЯ", "50 ходов без взятий и ходов пешками."
        if self.game.result == "repetition":
            return "НИЧЬЯ", "Троекратное повторение позиции."
        if self.game.result == "material":
            return "НИЧЬЯ", "Недостаточно материала для мата."
        return "ПАРТИЯ ОКОНЧЕНА", ""

    def _rules_text(self):
        lines = []
        if self.settings.failed_capture_enabled:
            lines.append(
                f"• Взятие может сорваться "
                f"({self.settings.failed_capture_chance}%): фигура исчезает."
            )
        else:
            lines.append("• Неудачные взятия отключены.")
        if self.settings.upgrader_enabled:
            lines.append("• Провал апгрейда уничтожает ставку.")
            lines.append("• Фактический шанс зависит от ставки и цели.")
            lines.append(
                f"• Апгрейдер тратит ход; перезарядка "
                f"{self.settings.cooldown} "
                f"{plural(self.settings.cooldown, 'ход', 'хода', 'ходов')}."
            )
        else:
            lines.append("• Апгрейдер отключён в настройках.")
        if getattr(self.game, "time_stop_enabled", False):
            lines.append(
                "• Тайм-стоп: раз в 4 хода король останавливает время; "
                "чем дольше ждёшь, тем больше ходов подряд."
            )
        lines.append("• Мат, пат и ничья завершают партию.")
        return "\n".join(lines)

    def _update_player_bars(self):
        diff = self.game.material_balance()
        for color in ("w", "b"):
            ui = self.player_ui[color]
            active = not self.game.game_over and self.game.turn == color
            check = active and self.game.check

            if check:
                accent, dot_fill = RED, RED
            elif active:
                accent, dot_fill = GREEN, GREEN
            else:
                accent, dot_fill = BORDER, BORDER
            ui["accent"].configure(bg=accent)
            ui["name"].configure(fg=TEXT if active else MUTED)

            ui["dot"].delete("all")
            px = self._px
            ui["dot"].create_oval(px(4), px(4), px(10), px(10), fill=dot_fill, outline="")
            if active:
                ui["state"].configure(
                    text="ШАХ" if check else "ходит",
                    fg=RED if check else GREEN,
                )
            else:
                ui["state"].configure(text="", fg=MUTED)

            if color == "w":
                ui["material"].configure(text=f"+{diff}" if diff > 0 else "")
            else:
                ui["material"].configure(text=f"+{-diff}" if diff < 0 else "")

    def _chances_summary(self):
        parts = [f"{k} {v}%" for k, v in self.settings.chances.items()]
        return "База: " + " · ".join(parts)

    def _can_open_upgrader(self):
        if not self.settings.upgrader_enabled:
            return False
        if self.game.game_over:
            return False
        if self.network is not None and self.my_color != self.game.turn:
            return False
        if self.game.cooldown[self.game.turn] > 0:
            return False
        return bool(self.game.upgradable_squares())

    def _update_upgrader_card(self):
        self.chances_summary_label.configure(text=self._chances_summary())
        can = self._can_open_upgrader()
        self.upgrade_btn.set_enabled(can)

        if not self.settings.upgrader_enabled:
            text, color = "Отключено в настройках", MUTED
        elif self.game.game_over:
            text, color = "Партия завершена", MUTED
        elif self.network is not None and self.my_color != self.game.turn:
            text, color = "Ход соперника", MUTED
        elif self.game.cooldown[self.game.turn] > 0:
            cd = self.game.cooldown[self.game.turn]
            text = (f"Перезарядка: {cd} "
                    f"{plural(cd, 'ход', 'хода', 'ходов')}")
            color = MUTED
        elif not self.game.upgradable_squares():
            text, color = "Нет фигур, доступных для ставки", MUTED
        else:
            text, color = "Доступен", GREEN
        self.upgrade_state_label.configure(text=text, fg=color)

        white_cd = self.game.cooldown["w"]
        black_cd = self.game.cooldown["b"]
        if white_cd or black_cd:
            cooldown_text = (f"Перезарядка — Белые: {white_cd} · "
                             f"Чёрные: {black_cd}")
            cooldown_color = "#9c968b"
        else:
            cooldown_text = "Перезарядка: нет ни у кого"
            cooldown_color = "#777369"
        self.cooldown_label.configure(text=cooldown_text, fg=cooldown_color)

    # ---------- overlays ----------

    def activate_time_stop(self):
        if self.network is not None and self.my_color != self.game.turn:
            self.toast("Сейчас ход соперника", YELLOW, 1200)
            return
        owner = self.game.turn
        moves = self.game.activate_time_stop()
        if not moves:
            if self.game.time_stop_active is not None:
                self.toast("Время уже остановлено", YELLOW, 1400)
            else:
                left = max(0, 4 - self.game.time_stop_charge[owner])
                self.toast(
                    f"Тайм-стоп заряжается: ещё {left} "
                    f"{plural(left, 'ход', 'хода', 'ходов')}",
                    YELLOW, 1800,
                )
            return
        self.selected = None
        self._destinations = set()
        king = find_king(self.game.board, owner)
        if king is not None:
            self._flash_sparkle(king[1], king[0], YELLOW)
        self.sound.play("notify")
        self.toast(
            f"Время остановлено: {moves} "
            f"{plural(moves, 'ход', 'хода', 'ходов')} подряд!",
            YELLOW, 2400,
        )
        self.refresh()
        self.broadcast_network_state(
            self.game.to_state(),
            {"time_stop": True, "moves": moves, "by": owner},
        )

    def open_upgrader(self):
        if self._overlay_open():
            return
        if self.network is not None and self.my_color != self.game.turn:
            self.toast("Сейчас ход соперника", YELLOW)
            return
        if self.game.game_over:
            self.toast("Партия уже завершена", YELLOW)
            return
        if not self.settings.upgrader_enabled:
            self.toast("Режим Upgrader отключён в настройках", YELLOW)
            return
        cd = self.game.cooldown[self.game.turn]
        if cd > 0:
            self.toast(
                f"Апгрейдер перезаряжается: ещё {cd} "
                f"{plural(cd, 'ход', 'хода', 'ходов')}",
                YELLOW,
            )
            return
        if not self.game.upgradable_squares():
            self.toast("Нет фигур, которые можно поставить", YELLOW)
            return
        self._upgrader = UpgraderOverlay(self)

    def on_upgrader_closed(self, applied, success, deposit):
        self._upgrader = None
        if applied:
            self.selected = None
        self.refresh()

        if not applied:
            if self._pending_game_over:
                self._show_game_over_if_needed()
            return

        if deposit:
            if success:
                self._flash_sparkle(deposit[0], deposit[1], YELLOW)
                self.toast(
                    f"Апгрейд успешен: {PIECE_NAMES[self.last_upgrade_target]}",
                    GREEN,
                )
            else:
                self._flash_explosion(deposit[0], deposit[1])
                self.toast("Апгрейд провалился — ставка уничтожена", RED)

        if self.game.game_over:
            self.root.after(900, self._show_game_over_if_needed)
        elif self._pending_game_over:
            self._show_game_over_if_needed()

    def post(self, func):
        """Thread-safe call into the Tk thread."""
        try:
            self._task_queue.put(func)
        except Exception:
            pass

    def open_four(self):
        if self.four_window is not None:
            try:
                self.four_window.lift()
                self.four_window.focus_set()
            except tk.TclError:
                self.four_window = None
            return
        if self._overlay_open():
            return
        self.four_window = FourPlayerWindow(self)

    # ---------- network ----------

    def open_network(self, mode="2p", four_window=None):
        if self.network is not None:
            if self._network_overlay is not None:
                self._network_overlay.lift()
            else:
                self._network_overlay = NetworkStatusOverlay(self)
            return
        if not HAS_MQTT or not HAS_CRYPTO:
            self.toast(
                "Для сети нужны paho-mqtt и cryptography "
                "(в standalone-сборке они уже внутри)",
                YELLOW, 3200,
            )
            return
        if self._overlay_open() and not (mode == "4p"
                                         and four_window is not None):
            return
        self._network_overlay = NetworkOverlay(self, mode, four_window)

    def on_network_event(self, data):
        if data.get("v") not in (None, NET_VERSION):
            return
        skin_id = data.get("skin")
        sender = data.get("_sender")
        if skin_id and sender:
            self._peer_skins[sender] = skin_id
            if (self.four_window is not None and self.network is not None
                    and self.network.mode == "4p"):
                self.four_window.update_peer_skin(sender, skin_id)
            self._update_peer_skin()
        kind = data.get("kind")
        if kind == "chat":
            self.receive_chat(
                data.get("_name") or "Игрок", data.get("text", ""),
            )
            return
        session = self.network
        if self._network_overlay is not None:
            self._network_overlay.handle_event(data)
        if session is None:
            return
        if data.get("mode") not in (None, session.mode):
            return
        if kind == "hello":
            session.handle_hello(data, data.get("_sender"))
        elif kind == "lobby":
            session.handle_lobby(data)
        elif kind == "start":
            if data.get("_sender") == session.host_pub:
                session.handle_start(data)
        elif kind == "state":
            if not session.started:
                return
            sender = data.get("_sender")
            allowed = {item.get("pub") for item in session.players}
            if sender and sender in allowed:
                try:
                    seq = int(data.get("seq", 0))
                except (TypeError, ValueError):
                    seq = 0
                if seq and seq <= self._net_seq.get(sender, 0):
                    return
                if seq:
                    self._net_seq[sender] = seq
                self.apply_network_state(data)
        elif kind == "leave":
            self.toast("Игрок покинул комнату", YELLOW)

    def start_network_game(self, session, players, state):
        self.network = session
        self.my_color = session.my_color
        self.online_players = players
        self._net_seq = {}
        for item in players:
            if item.get("pub") and item.get("skin"):
                self._peer_skins[item["pub"]] = item["skin"]
        if session.mode == "2p":
            self.game.load_state(state)
            self.selected = None
            self._destinations = set()
            self._pending_game_over = False
            self._dismiss_banner()
            self._update_peer_skin()
            self.refresh()
            self.toast(
                f"Сетевая игра: вы {'белые' if self.my_color == 'w' else 'чёрные'}",
                GREEN, 2600,
            )
        else:
            if self.four_window is None:
                self.four_window = FourPlayerWindow(self)
            self.four_window.start_online(session, players, state)
        if self._network_overlay is not None:
            try:
                self._network_overlay.close(keep_session=True)
            except tk.TclError:
                self._network_overlay = None

    def _update_peer_skin(self):
        if self.network is None or self.network.mode != "2p":
            return
        peer_id = None
        for item in self.network.players:
            if item.get("pub") != self.network.pub_b64:
                peer_id = self._peer_skins.get(item.get("pub"))
                break
        if peer_id == self.opponent_skin_id:
            return
        self.opponent_skin_id = peer_id
        self.opponent_skin = (self.skin_manager.get(peer_id)
                              if peer_id else None) or self.skin
        self._draw_avatar("w")
        self._draw_avatar("b")
        self.refresh()

    def apply_network_state(self, data):
        state = data.get("state")
        if not state:
            return
        info = data.get("info") or {}
        if self.network is not None:
            self.network.last_state = state
        mode = data.get("mode")
        if mode == "2p":
            self._animating = False
            self._anim_hide = set()
            try:
                self.canvas.delete("anim_piece")
                self.canvas.delete("anim_rook")
            except (AttributeError, tk.TclError):
                pass
            self.game.load_state(state)
            self.selected = None
            self._destinations = set()
            self._pending_game_over = False
            self._dismiss_banner()
            self.refresh()
            self._play_remote_sound(info)
            if self.game.game_over:
                self._schedule_game_over(450)
        elif mode == "4p" and self.four_window is not None:
            self.four_window.apply_network_state(state, info)

    def _play_remote_sound(self, info):
        if info.get("time_stop"):
            self.sound.play("notify")
            by = info.get("by")
            who = "Соперник" if by != self.my_color else "Вы"
            self.toast(
                f"{who} остановил время: {info.get('moves', 2)} "
                f"{plural(int(info.get('moves', 2)), 'ход', 'хода', 'ходов')}",
                YELLOW, 2200,
            )
            return
        if "time_stop_setting" in info:
            self.toast(
                "Тайм-стоп " + ("включён" if info.get("time_stop_setting")
                                else "выключен"),
                YELLOW, 1600,
            )
            return
        if "upgrade" in info:
            self.sound.play("promote" if info.get("upgrade") else "capture")
        elif info.get("promoted"):
            self.sound.play("promote")
        elif info.get("captured"):
            self.sound.play("capture")
        elif info.get("castle"):
            self.sound.play("castle")
        elif info:
            self.sound.play("move")
        if self.game.game_over:
            if self.game.winner == self.my_color and self.my_color:
                self.sound.play("win")
            elif self.game.result == "draw":
                self.sound.play("draw")
            else:
                self.sound.play("lose")
        elif self.game.check:
            self.sound.play("check")

    def broadcast_network_state(self, state, info=None):
        if self.network is not None and self.network.started:
            self.network.broadcast_state(state, info)

    # ---------- room chat ----------

    def clear_chat(self):
        self.chat_log.clear()
        self._refresh_chat_panels()

    def _refresh_chat_panels(self):
        alive = []
        for panel in list(self._chat_panels):
            try:
                if panel.winfo_exists():
                    panel.refresh_log()
                    alive.append(panel)
            except tk.TclError:
                pass
        self._chat_panels = alive

    def _chat_visible(self):
        for panel in self._chat_panels:
            try:
                if panel.winfo_ismapped():
                    return True
            except tk.TclError:
                pass
        return False

    def receive_chat(self, name, text, own=False):
        text = " ".join(str(text or "").replace("\n", " ").split())[:300]
        if not text:
            return
        name = (str(name or "Игрок").strip() or "Игрок")[:24]
        self.chat_log.append(
            (time.strftime("%H:%M"), name, text, bool(own))
        )
        if len(self.chat_log) > 100:
            del self.chat_log[:-100]
        self._refresh_chat_panels()
        if not own and not self._chat_visible():
            self.toast(f"{name}: {text}", YELLOW, 2600)

    def send_chat(self, text):
        text = " ".join(str(text or "").replace("\n", " ").split())[:300]
        if not text:
            return False
        session = self.network
        if session is None or not session.connected:
            self.toast("Сначала создай комнату или войди", YELLOW, 1800)
            return False
        session.publish({"kind": "chat", "text": text})
        self.receive_chat(session.name, text, own=True)
        return True

    def open_chat(self):
        if self.network is None:
            self.toast("Чата нет: сначала подключись к комнате",
                       YELLOW, 1800)
            return
        if self._network_chat_overlay is not None:
            try:
                self._network_chat_overlay.lift()
                return
            except tk.TclError:
                self._network_chat_overlay = None
        self._network_chat_overlay = NetworkChatOverlay(self)

    def close_network(self):
        if self._network_chat_overlay is not None:
            try:
                self._network_chat_overlay.close()
            except tk.TclError:
                pass
            self._network_chat_overlay = None
        if self._network_overlay is not None:
            try:
                self._network_overlay.close()
            except tk.TclError:
                pass
            self._network_overlay = None
        if self.network is not None:
            self.network.close()
            self.network = None
        self.my_color = None
        self.online_players = []
        self.opponent_skin = None
        self.opponent_skin_id = None
        self._peer_skins = {}
        self._net_seq = {}
        if self.four_window is not None:
            self.four_window.network = None
            self.four_window.my_color = None
            self.four_window.refresh()
        self.refresh()

    def open_settings(self):
        if self._overlay_open():
            return
        self._settings_overlay = SettingsOverlay(self)

    def on_settings_closed(self):
        self._settings_overlay = None
        if self._zoom_after is not None:
            try:
                self.root.after_cancel(self._zoom_after)
            except tk.TclError:
                pass
            self._zoom_after = None
        self._apply_zoom()
        self.refresh()
        if self._pending_game_over:
            self._show_game_over_if_needed()

    def on_settings_changed(self):
        state = read_state()
        changed = False
        values = {
            "ui_scale": self.settings.ui_scale,
            "sound_enabled": bool(self.settings.sound_enabled),
            "sound_volume": int(self.settings.sound_volume),
            "sound_pack": self.settings.sound_pack,
            "animation_pack": self.settings.animation_pack,
            "animations_enabled": bool(self.settings.animations_enabled),
            "time_stop_enabled": bool(self.settings.time_stop_enabled),
            "four_map": self.settings.four_map,
            "four_auto_queen": bool(self.settings.four_auto_queen),
            "four_points": bool(self.settings.four_points),
            "four_castling": bool(self.settings.four_castling),
            "four_double_pawn": bool(self.settings.four_double_pawn),
            "four_en_passant": bool(self.settings.four_en_passant),
        }
        for key, value in values.items():
            if state.get(key) != value:
                state[key] = value
                changed = True
        if changed:
            write_state(state)
        self._apply_time_stop_setting()
        if abs(self._compute_scale() - self.S) > 0.001:
            # Rebuilding the whole main screen on every +/- click froze the
            # UI (especially on Windows). Update the value immediately and
            # rebuild once, after a short pause.
            if self._zoom_after is not None:
                try:
                    self.root.after_cancel(self._zoom_after)
                except tk.TclError:
                    pass
            self._zoom_after = self.root.after(180, self._apply_zoom)
        else:
            if self._zoom_after is not None:
                try:
                    self.root.after_cancel(self._zoom_after)
                except tk.TclError:
                    pass
                self._zoom_after = None
            self.refresh()

    def _apply_time_stop_setting(self):
        """Apply the toggle to a local/hosted 2P game immediately."""
        if self.network is not None and not self.network.host:
            return
        enabled = bool(self.settings.time_stop_enabled)
        if self.game.time_stop_enabled == enabled:
            return
        self.game.time_stop_enabled = enabled
        if not enabled:
            self.game.cancel_time_stop(pass_turn=True)
        self.refresh()
        if (self.network is not None and self.network.started
                and self.network.host):
            self.broadcast_network_state(
                self.game.to_state(),
                {"time_stop_setting": enabled},
            )

    # ---------- restart ----------

    def restart_game(self):
        if self.network is not None and self.my_color != "w":
            self.toast("Новую партию начинает хост (белые)", YELLOW)
            return
        if self._promotion is not None:
            self._cancel_promotion(redraw=False)
        if self._upgrader:
            self._upgrader.force_close()
            self._upgrader = None
        if self._settings_overlay:
            self._settings_overlay.force_close()
            self._settings_overlay = None
        if self._import_overlay:
            self._import_overlay.force_close()
            self._import_overlay = None
        if self._editor:
            self._editor.force_close()
            self._editor = None
        self._dismiss_banner()
        self._hide_toast()
        self._animating = False
        self._anim_hide = set()
        try:
            self.canvas.delete("anim_piece")
            self.canvas.delete("anim_rook")
        except (AttributeError, tk.TclError):
            pass
        self.game.reset()
        self.game.time_stop_enabled = bool(self.settings.time_stop_enabled)
        self.selected = None
        self.last_upgrade_deposit = None
        self._destinations = set()
        self._pending_game_over = False
        self._fx_generation += 1
        self.canvas.delete("fx")
        self.refresh()
        self.broadcast_network_state(self.game.to_state(),
                                     {"new_game": True})
        self.toast("Новая партия", GREEN, 1600)

    # ---------- toasts ----------

    def toast(self, text, accent=GREEN, duration=2800):
        px = self._px
        sf = self._sf
        self._hide_toast()
        frame = tk.Frame(self.board_wrap, bg="#171614",
                         highlightbackground=accent,
                         highlightthickness=max(1, px(1)))
        bar = tk.Frame(frame, bg=accent, width=max(2, px(4)))
        bar.pack(side="left", fill="y")
        label = tk.Label(frame, text=text, bg="#171614", fg=TEXT,
                         font=sf(11, True), padx=px(12), pady=px(8),
                         wraplength=px(430), justify="left")
        label.pack(side="left")
        frame.place(relx=0.5, y=px(10), anchor="n")
        frame.lift()
        self._toast_frame = frame
        self._toast_after = self.root.after(duration, self._hide_toast)

    def _hide_toast(self):
        if self._toast_after is not None:
            try:
                self.root.after_cancel(self._toast_after)
            except tk.TclError:
                pass
            self._toast_after = None
        if self._toast_frame is not None:
            try:
                self._toast_frame.destroy()
            except tk.TclError:
                pass
            self._toast_frame = None

    # ---------- effects ----------

    def _effect_step(self, generation):
        return generation == self._fx_generation

    def _flash_explosion(self, r, c):
        generation = self._fx_generation
        px = self._px
        S = self.S
        cx = c * self.cell + self.cell / 2
        cy = r * self.cell + self.cell / 2
        particles = []
        colors = [YELLOW, ORANGE, "#ff6a3d", "#ffffff", "#b8a98e", "#8f8a80"]
        for _ in range(34):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(3.0, 10.5) * S
            size = random.uniform(3.0, 8.5) * S
            item = self.canvas.create_oval(
                cx - size, cy - size, cx + size, cy + size,
                fill=random.choice(colors), outline="", tags=("fx",),
            )
            particles.append([
                item, cx, cy,
                math.cos(angle) * speed,
                math.sin(angle) * speed - 2.4 * S,
                size,
            ])
        ring_outer = self.canvas.create_oval(
            cx - 9 * S, cy - 9 * S, cx + 9 * S, cy + 9 * S,
            outline=ORANGE, width=max(1, px(5)), tags=("fx",),
        )
        ring_inner = self.canvas.create_oval(
            cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S,
            outline=YELLOW, width=max(1, px(2)), tags=("fx",),
        )
        flash = self.canvas.create_oval(
            cx - 30 * S, cy - 30 * S, cx + 30 * S, cy + 30 * S,
            fill="#fff6c0", outline="", tags=("fx",),
        )
        self.canvas.tag_raise("fx")

        frames = 0

        def step():
            nonlocal frames, ring_outer, ring_inner, flash
            if not self._effect_step(generation):
                return
            try:
                if not self.canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            frames += 1
            if flash:
                flash_radius = max(px(4), 30 * S - frames * 3.5 * S)
                try:
                    self.canvas.coords(flash, cx - flash_radius,
                                       cy - flash_radius, cx + flash_radius,
                                       cy + flash_radius)
                except tk.TclError:
                    return
                if frames >= 8:
                    self.canvas.delete(flash)
                    flash = None
            alive = False
            for p in particles:
                item, x, y, vx, vy, size = p
                if size <= 0.7:
                    continue
                alive = True
                vx *= 0.97
                vy = vy * 0.97 + 0.46 * S
                x += vx
                y += vy
                size *= 0.925
                p[1], p[2], p[3], p[4], p[5] = x, y, vx, vy, size
                try:
                    self.canvas.coords(item, x - size, y - size,
                                       x + size, y + size)
                except tk.TclError:
                    return
            if ring_outer:
                radius_outer = 9 + frames * 4.4
                radius_inner = 6 + frames * 3.0
                try:
                    self.canvas.coords(ring_outer, cx - radius_outer,
                                       cy - radius_outer, cx + radius_outer,
                                       cy + radius_outer)
                    self.canvas.itemconfigure(
                        ring_outer,
                        width=max(1, int(round((5 - frames // 9) * S))),
                    )
                    self.canvas.coords(ring_inner, cx - radius_inner,
                                       cy - radius_inner, cx + radius_inner,
                                       cy + radius_inner)
                    self.canvas.itemconfigure(
                        ring_inner,
                        width=max(1, int(round((2 - frames // 16) * S))),
                    )
                except tk.TclError:
                    return
            if frames >= 16:
                for ring in (ring_outer, ring_inner):
                    if ring:
                        try:
                            self.canvas.delete(ring)
                        except tk.TclError:
                            pass
                ring_outer = None
                ring_inner = None
            if (alive or frames < 16) and frames < 42:
                self.root.after(18, step)
            else:
                self.canvas.delete("fx")

        self.root.after(18, step)

    def _flash_sparkle(self, r, c, color=YELLOW):
        generation = self._fx_generation
        px = self._px
        S = self.S
        cx = c * self.cell + self.cell / 2
        cy = r * self.cell + self.cell / 2
        particles = []
        colors = [color, "#fff5b8", "#ffffff", GREEN]
        for _ in range(20):
            angle = random.uniform(-math.pi * 0.9, -math.pi * 0.1)
            speed = random.uniform(1.2, 4.5) * S
            size = random.uniform(1.8, 4.5) * S
            item = self.canvas.create_oval(
                cx - size, cy - size, cx + size, cy + size,
                fill=random.choice(colors), outline="", tags=("fx",),
            )
            particles.append([
                item, cx, cy,
                math.cos(angle) * speed,
                math.sin(angle) * speed - 1.0 * S,
                size,
            ])
        ring = self.canvas.create_oval(
            cx - 12 * S, cy - 12 * S, cx + 12 * S, cy + 12 * S,
            outline=color, width=max(1, px(3)), tags=("fx",),
        )
        self.canvas.tag_raise("fx")

        frames = 0

        def step():
            nonlocal frames, ring
            if not self._effect_step(generation):
                return
            try:
                if not self.canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            frames += 1
            alive = False
            for p in particles:
                item, x, y, vx, vy, size = p
                if size <= 0.6:
                    continue
                alive = True
                vy += 0.045 * S
                x += vx
                y += vy
                size *= 0.945
                p[1], p[2], p[5] = x, y, size
                try:
                    self.canvas.coords(item, x - size, y - size,
                                       x + size, y + size)
                except tk.TclError:
                    return
            radius = 12 * S + frames * 2.5 * S
            try:
                self.canvas.coords(ring, cx - radius, cy - radius,
                                   cx + radius, cy + radius)
                self.canvas.itemconfigure(
                    ring,
                    width=max(1, int(round((3 - frames // 12) * S))),
                )
            except tk.TclError:
                return
            if frames >= 14:
                try:
                    self.canvas.delete(ring)
                except tk.TclError:
                    pass
                ring = None
            if (alive or frames < 14) and frames < 40:
                self.root.after(18, step)
            else:
                self.canvas.delete("fx")

        self.root.after(18, step)

    # ---------- game over ----------

    def _schedule_game_over(self, delay):
        self.root.after(delay, self._show_game_over_if_needed)

    def _show_game_over_if_needed(self):
        if self.game.game_over:
            self._show_game_over()

    def _show_game_over(self):
        px = self._px
        sf = self._sf
        if self._overlay_open():
            self._pending_game_over = True
            return
        if self._banner is not None:
            self._pending_game_over = False
            return

        self._pending_game_over = False
        self._hide_toast()
        self._banner_visible = True
        self.draw_board()

        title, sub = self._result_text()
        accent = GREEN if self.game.result == "checkmate" else YELLOW

        banner = tk.Frame(self.board_wrap, bg=PANEL_2,
                          highlightbackground=BORDER,
                          highlightthickness=max(1, px(1)))
        accent_bar = tk.Frame(banner, bg=accent, height=max(2, px(4)))
        accent_bar.pack(fill="x")
        inner = tk.Frame(banner, bg=PANEL_2)
        inner.pack(fill="both", expand=True, padx=px(22), pady=px(16))

        tk.Label(inner, text="ПАРТИЯ ОКОНЧЕНА", bg=PANEL_2, fg=MUTED,
                 font=sf(8, True)).pack(anchor="w")
        tk.Label(inner, text=title, bg=PANEL_2, fg=TEXT,
                 font=sf(30, True)).pack(anchor="w", pady=(px(2), 0))
        tk.Label(inner, text=sub, bg=PANEL_2, fg=MUTED,
                 font=sf(11), wraplength=px(370),
                 justify="left", anchor="w").pack(
            anchor="w", pady=(px(2), px(14)))

        row = tk.Frame(inner, bg=PANEL_2)
        row.pack(fill="x")
        restart = RoundedButton(
            row, "НОВАЯ ПАРТИЯ", self.restart_game,
            width=px(190), height=px(42), bg=PANEL_2,
            fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=sf(10, True), radius=px(10),
        )
        restart.pack(side="left")
        look = RoundedButton(
            row, "ПОСМОТРЕТЬ", self._dismiss_banner,
            width=px(178), height=px(42), bg=PANEL_2,
            fill="#3a3835", hover="#4a4742", fg=TEXT,
            font=sf(10, True), radius=px(10),
        )
        look.pack(side="right")

        banner.place(relx=0.5, rely=0.5, anchor="center", width=px(440))
        banner.lift()
        self._banner = banner

    def _dismiss_banner(self):
        if self._banner is not None:
            try:
                self._banner.destroy()
            except tk.TclError:
                pass
            self._banner = None
        self._banner_visible = False
        self._pending_game_over = False
        if hasattr(self, "canvas"):
            self.draw_board()


# ============================================================
# ONLINE ROOM (E2E ENCRYPTED MQTT RELAY)
# ============================================================

NET_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
NET_BROKERS = ("broker.hivemq.com", "broker.emqx.io")
NET_VERSION = 1


def new_room_code():
    raw = "".join(secrets.choice(NET_ALPHABET) for _ in range(12))
    return "-".join((raw[:4], raw[4:8], raw[8:]))


def normalize_room_code(code):
    return "".join(ch for ch in (code or "").upper()
                   if ch.isalnum())


def format_room_code(code):
    raw = normalize_room_code(code)
    if len(raw) == 12:
        return "-".join((raw[:4], raw[4:8], raw[8:]))
    return raw


def room_hash(code):
    return hashlib.sha256(normalize_room_code(code).encode()).hexdigest()[:24]


def load_identity():
    """Permanent Ed25519 identity; no account or personal data involved."""
    if not HAS_CRYPTO:
        return None, None
    path = DATA_DIR / "identity.json"
    raw = None
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            raw = base64.b64decode(data.get("private", ""))
    except Exception:
        raw = None
    if not raw or len(raw) != 32:
        raw = secrets.token_bytes(32)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"private": base64.b64encode(raw).decode()}),
                            encoding="utf-8")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        except OSError:
            pass
    private = ed25519.Ed25519PrivateKey.from_private_bytes(raw)
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw,
    )
    return private, public


def local_player_name():
    path = DATA_DIR / "profile.json"
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            name = str(data.get("name", "")).strip()
            if name:
                return name[:24]
    except Exception:
        pass
    return "Игрок"


def save_player_name(name):
    path = DATA_DIR / "profile.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"name": name[:24]}, ensure_ascii=False),
                        encoding="utf-8")
    except OSError:
        pass


class NetworkSession:
    """Dumb encrypted relay + lobby. No player is a server.

    Every message is AES-GCM encrypted and Ed25519 signed. The public
    MQTT broker sees only a hashed room topic, ciphertext and timing.
    """

    def __init__(self, app, mode, code, name, host=False):
        self.app = app
        self.mode = mode
        self.code = normalize_room_code(code)
        self.name = (name or "Игрок")[:24]
        self.host = bool(host)
        if mode == "2p":
            self.color_order = ["w", "b"]
        else:
            variant = FOUR_VARIANTS.get(
                getattr(app.settings, "four_map", "classic_cross_14"),
                FOUR_VARIANTS["classic_cross_14"],
            )
            self.color_order = [seat["color"] for seat in variant["seats"]]
        self.seats_count = len(self.color_order)
        self.topic = f"chessupgrader/v1/{mode}/" + room_hash(self.code)
        self.key = hashlib.scrypt(
            self.code.encode(), salt=b"chess-upgrader-v1",
            n=2 ** 14, r=8, p=1, dklen=32,
        )
        self.private, self.public = load_identity()
        self.pub_b64 = base64.b64encode(self.public).decode() \
            if self.public else ""
        self.players = ([{"name": self.name, "pub": self.pub_b64}]
                        if host else [])
        self.pending = {}
        self.host_pub = self.pub_b64 if host else None
        self.accepted = {self.pub_b64: self.name} if host else {}
        self.skins_by_pub = {self.pub_b64: app.skin.id}
        self.started = False
        self.my_color = None
        self.last_state = None
        self.seq = 0
        self.client = None
        self.connected = False
        self._closed = False
        self._pending_hello = True
        self._hello_after = None

    # ---------- connection ----------

    def connect(self):
        if not HAS_MQTT or not HAS_CRYPTO:
            self.app.post(lambda: self.app.on_network_event(
                {"kind": "error", "message": "Нет paho-mqtt/cryptography"}
            ))
            return
        client_id = "cu_" + secrets.token_hex(8)
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
        )
        try:
            self.client.tls_set()
        except Exception:
            pass
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect
        self.client.reconnect_delay_set(1, 8)
        self.client.connect_async(NET_BROKERS[0], 8883, keepalive=30)
        self.client.loop_start()
        self._schedule_hello(2200)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = True
        try:
            client.subscribe(self.topic, qos=1)
        except Exception:
            pass
        self.app.post(lambda: self.app.on_network_event(
            {"kind": "connected", "mode": self.mode}
        ))
        if self._pending_hello:
            self._send_hello()

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        if not self._closed:
            self.app.post(lambda: self.app.on_network_event(
                {"kind": "disconnected", "mode": self.mode}
            ))

    def _schedule_hello(self, delay=2500):
        if self._closed or self.started:
            return
        try:
            self._hello_after = self.app.root.after(
                delay, self._hello_tick
            )
        except (AttributeError, tk.TclError):
            self._hello_after = None

    def _hello_tick(self):
        self._hello_after = None
        if self._closed or self.started:
            return
        if self.connected:
            self._send_hello()
        self._schedule_hello()

    def _cancel_hello(self):
        if self._hello_after is not None:
            try:
                self.app.root.after_cancel(self._hello_after)
            except (AttributeError, tk.TclError):
                pass
            self._hello_after = None

    def _on_message(self, client, userdata, message):
        try:
            envelope = json.loads(message.payload.decode("utf-8"))
            nonce = base64.b64decode(envelope["n"])
            cipher = base64.b64decode(envelope["d"])
            pub = base64.b64decode(envelope["p"])
            signature = base64.b64decode(envelope["s"])
            ed25519.Ed25519PublicKey.from_public_bytes(pub).verify(
                signature, nonce + cipher,
            )
            clear = AESGCM(self.key).decrypt(nonce, cipher, self.topic.encode())
            data = json.loads(clear.decode("utf-8"))
        except Exception:
            return
        sender = envelope.get("p")
        if sender == self.pub_b64:
            return
        data["_sender"] = sender
        data["_name"] = data.get("name", "")
        self.app.post(lambda d=data: self.app.on_network_event(d))

    def close(self):
        self._closed = True
        self._cancel_hello()
        try:
            if self.client is not None and self.connected:
                self.publish({"kind": "leave"}, retain=False)
                self.client.disconnect()
                self.client.loop_stop()
        except Exception:
            pass
        self.client = None

    # ---------- crypto / publish ----------

    def publish(self, data, retain=False):
        if self.client is None or not HAS_CRYPTO:
            return
        self.seq += 1
        data = dict(data)
        data.update({
            "v": NET_VERSION,
            "mode": self.mode,
            "room": room_hash(self.code),
            "name": self.name,
            "skin": getattr(self.app.skin, "id", ""),
            "seq": self.seq,
        })
        clear = json.dumps(data, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
        nonce = os.urandom(12)
        cipher = AESGCM(self.key).encrypt(nonce, clear, self.topic.encode())
        signature = self.private.sign(nonce + cipher)
        envelope = {
            "v": NET_VERSION,
            "n": base64.b64encode(nonce).decode(),
            "d": base64.b64encode(cipher).decode(),
            "p": self.pub_b64,
            "s": base64.b64encode(signature).decode(),
        }
        try:
            self.client.publish(self.topic,
                                json.dumps(envelope, separators=(",", ":")),
                                qos=1, retain=retain)
        except Exception:
            pass

    def _send_hello(self):
        self.publish({
            "kind": "hello",
            "host_pub": self.host_pub,
            "seats": self.seats_count,
            "colors": list(self.color_order),
        })

    # ---------- lobby ----------

    def _colors(self):
        return list(self.color_order)

    def _players_payload(self):
        colors = self._colors()
        return [
            {"name": item["name"], "pub": item["pub"],
             "color": colors[i] if i < len(colors) else "",
             "skin": self.skins_by_pub.get(item["pub"], "")}
            for i, item in enumerate(self.players)
        ]

    def handle_hello(self, data, sender):
        if data.get("skin"):
            self.skins_by_pub[sender] = data["skin"]
        if not self.host:
            if self.host_pub is None:
                self.host_pub = data.get("host_pub")
            colors = data.get("colors")
            if colors:
                self.color_order = list(colors)
                self.seats_count = len(colors)
            elif data.get("seats"):
                self.seats_count = int(data.get("seats"))
            return
        if sender in self.accepted:
            if self.host and self.started and self.last_state is not None:
                self.publish({
                    "kind": "start",
                    "to": sender,
                    "players": self._players_payload(),
                    "state": self.last_state,
                })
            else:
                self.publish({"kind": "lobby",
                              "host_pub": self.host_pub,
                              "players": self._players_payload(),
                              "to": sender})
            return
        if sender in self.pending:
            return
        seats = self.seats_count
        if len(self.players) + len(self.pending) >= seats:
            self.publish({"kind": "reject", "to": sender,
                          "message": "Комната заполнена"})
            return
        self.pending[sender] = data.get("name", "Игрок")[:24]
        self.app.post(lambda: self.app.on_network_event({
            "kind": "pending", "pub": sender,
            "name": self.pending[sender], "mode": self.mode,
        }))

    def accept(self, pub):
        name = self.pending.pop(pub, None)
        if name is None:
            return
        self.accepted[pub] = name
        self.players.append({"name": name, "pub": pub})
        payload = self._players_payload()
        self.publish({"kind": "lobby", "host_pub": self.host_pub,
                      "players": payload})
        self.app.post(lambda: self.app.on_network_event({
            "kind": "lobby", "players": payload, "mode": self.mode,
        }))

    def reject(self, pub):
        self.pending.pop(pub, None)
        self.publish({"kind": "reject", "to": pub,
                      "message": "Хост отклонил подключение"})

    def handle_lobby(self, data):
        players = data.get("players") or []
        if not self.host:
            self.players = players
            colors = [item.get("color") for item in players
                      if item.get("color")]
            if colors:
                self.color_order = colors
                self.seats_count = len(colors)
            if self.pub_b64 in [item.get("pub") for item in players]:
                self.accepted[self.pub_b64] = self.name
            self.host_pub = data.get("host_pub") or self.host_pub

    def start_game(self):
        if not self.host:
            return
        seats = self.seats_count
        if len(self.players) < seats:
            return
        colors = self._colors()
        players = self._players_payload()
        my_color = colors[0]
        if self.mode == "2p":
            game = ChessGame()
            game.time_stop_enabled = bool(
                getattr(self.app.settings, "time_stop_enabled", False)
            )
            game_state = game.to_state()
        else:
            game = FourPlayerGame(self.app.settings.four_map)
            game.auto_queen = bool(self.app.settings.four_auto_queen)
            game.points_enabled = bool(self.app.settings.four_points)
            game.castling_enabled = bool(self.app.settings.four_castling)
            game.double_pawn = bool(self.app.settings.four_double_pawn)
            game.en_passant_enabled = bool(self.app.settings.four_en_passant)
            game_state = game.to_state()
        self.started = True
        self._cancel_hello()
        self.my_color = my_color
        self.last_state = game_state
        self.publish({"kind": "start", "host_pub": self.host_pub,
                      "players": players, "state": game_state,
                      "seats": self.seats_count,
                      "colors": list(self.color_order)})
        self.app.post(lambda: self.app.start_network_game(
            self, players, game_state,
        ))

    def handle_start(self, data):
        players = data.get("players") or []
        state = data.get("state")
        if not state or (self.started and self.last_state == state):
            return
        self.host_pub = data.get("host_pub") or self.host_pub
        self.started = True
        self._cancel_hello()
        self.players = players
        colors = data.get("colors") or [item.get("color") for item in players
                                        if item.get("color")]
        if colors:
            self.color_order = list(colors)
        self.seats_count = int(data.get("seats", len(self.color_order)))
        self.last_state = state
        for item in players:
            if item.get("pub") == self.pub_b64:
                self.my_color = item.get("color")
                break
        self.app.post(lambda: self.app.start_network_game(
            self, players, state,
        ))

    def broadcast_state(self, state, info=None):
        self.last_state = state
        self.publish({"kind": "state", "state": state,
                      "info": info or {}})


class ChatPanel(tk.Frame):
    """Small encrypted-room chat with quick phrases and emoji."""

    def __init__(self, parent, app, width=280):
        super().__init__(parent, bg=PANEL, width=width,
                         highlightbackground=BORDER, highlightthickness=1)
        self.app = app
        self.pack_propagate(False)
        self._build()
        app._chat_panels.append(self)
        self.refresh_log()

    def _build(self):
        header = tk.Frame(self, bg=PANEL_2)
        header.pack(fill="x")
        tk.Label(header, text="ЧАТ", bg=PANEL_2, fg=TEXT,
                 font=ui_font(11, True)).pack(side="left", padx=10,
                                              pady=(7, 5))
        tk.Label(header, text="E2E", bg=PANEL_2, fg=GREEN,
                 font=ui_font(8, True)).pack(side="right", padx=10)

        input_row = tk.Frame(self, bg=PANEL)
        input_row.pack(side="bottom", fill="x", padx=6, pady=(2, 6))
        self.entry = tk.Entry(
            input_row, bg="#131313", fg=TEXT, insertbackground=TEXT,
            relief="flat", font=ui_font(9), highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=GREEN,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.entry.bind("<Return>", self._send_event)
        RoundedButton(
            input_row, "→", self._send_event, width=40, height=27,
            bg=PANEL, fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(12, True), radius=6,
        ).pack(side="right", padx=(5, 0))

        emoji_row = tk.Frame(self, bg=PANEL_2)
        emoji_row.pack(side="bottom", fill="x", padx=5, pady=(2, 2))
        for i, emoji in enumerate(CHAT_EMOJI):
            emoji_row.grid_columnconfigure(i, weight=1)
            tk.Button(
                emoji_row, text=emoji, command=lambda e=emoji: self._send(e),
                bg=PANEL_2, fg=TEXT, activebackground="#3a3733",
                activeforeground=TEXT, relief="flat", bd=0,
                highlightthickness=0, font=ui_font(12), padx=0, pady=0,
                width=2,
            ).grid(row=0, column=i, sticky="ew")

        presets = tk.Frame(self, bg=PANEL)
        presets.pack(side="bottom", fill="x", padx=5, pady=(3, 1))
        presets.grid_columnconfigure(0, weight=1)
        presets.grid_columnconfigure(1, weight=1)
        for i, phrase in enumerate(CHAT_PRESETS):
            RoundedButton(
                presets, phrase, lambda p=phrase: self._send(p),
                width=122, height=23, bg=PANEL, fill="#33312d",
                hover="#45423e", fg=MUTED, font=ui_font(8),
                radius=6,
            ).grid(row=i // 2, column=i % 2, padx=2, pady=2,
                   sticky="ew")

        text_wrap = tk.Frame(self, bg=PANEL)
        text_wrap.pack(side="top", fill="both", expand=True,
                       padx=6, pady=(4, 3))
        self.text = tk.Text(
            text_wrap, bg="#131313", fg=TEXT, relief="flat", bd=0,
            font=ui_font(9), wrap="word", state="disabled",
            padx=6, pady=5, height=7, highlightthickness=0,
        )
        self.text.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(
            text_wrap, command=self.text.yview, bg="#2b2925",
            troughcolor="#131313", activebackground="#45423e",
            relief="flat", bd=0, width=9,
        )
        scroll.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=scroll.set)
        self.text.tag_configure("time", foreground=DIM, font=ui_font(8))
        self.text.tag_configure("name", foreground=GREEN,
                                font=ui_font(9, True))
        self.text.tag_configure("own", foreground=YELLOW,
                                font=ui_font(9, True))
        self.text.tag_configure("msg", foreground=TEXT, font=ui_font(9))
        self.text.tag_configure("empty", foreground=DIM,
                                font=ui_font(9))

    def refresh_log(self):
        try:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            entries = self.app.chat_log[-100:]
            if not entries:
                self.text.insert("end", "Пока пусто. Напиши GG.\n", "empty")
            for stamp, name, message, own in entries:
                self.text.insert("end", f"{stamp} ", "time")
                self.text.insert("end", ("Вы" if own else name) + ": ",
                                 "own" if own else "name")
                self.text.insert("end", message + "\n", "msg")
            self.text.configure(state="disabled")
            self.text.see("end")
        except tk.TclError:
            pass

    def _send_event(self, _event=None):
        self._send(self.entry.get())
        return "break"

    def _send(self, text):
        if self.app.send_chat(text):
            try:
                self.entry.delete(0, "end")
            except tk.TclError:
                pass

    def destroy(self):
        try:
            self.app._chat_panels.remove(self)
        except (AttributeError, ValueError):
            pass
        super().destroy()


class NetworkOverlay(tk.Toplevel):
    def __init__(self, app, mode="2p", four_window=None):
        super().__init__(app.root)
        self.app = app
        self.mode = mode
        self.four_window = four_window
        self.session = None
        self._pending_rows = {}
        self.title("Сетевая игра")
        self.configure(bg=ROOT_BG)
        self.geometry("900x620")
        self.resizable(False, False)
        try:
            self.attributes("-topmost", True)
            if self.tk.call("tk", "windowingsystem") == "x11":
                self.attributes("-type", "dialog")
        except tk.TclError:
            pass
        self.transient(app.root)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.lift()

    def _build(self):
        card = tk.Frame(self, bg=PANEL, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        header = tk.Frame(card, bg=PANEL, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="СЕТЕВАЯ ИГРА", bg=PANEL, fg=TEXT,
                 font=ui_font(20, True)).pack(side="left", padx=18)
        tk.Label(header, text="2 игрока" if self.mode == "2p" else "4 игрока",
                 bg=PANEL, fg=GREEN, font=ui_font(11, True)).pack(
            side="left", pady=(4, 0))
        RoundedButton(header, "×", self.close, width=34, height=34,
                      bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
                      font=ui_font(18), radius=8).pack(side="right", padx=14)

        content = tk.Frame(card, bg=PANEL)
        content.pack(fill="both", expand=True, padx=18)

        body = tk.Frame(content, bg=PANEL)
        body.pack(side="left", fill="both", expand=True)
        chat_wrap = tk.Frame(content, bg=PANEL, width=286)
        chat_wrap.pack(side="right", fill="y", padx=(14, 0))
        chat_wrap.pack_propagate(False)
        self.chat_panel = ChatPanel(chat_wrap, self.app)
        self.chat_panel.pack(fill="both", expand=True)

        tk.Label(body, text="Имя", bg=PANEL, fg=MUTED,
                 font=ui_font(10)).pack(anchor="w", pady=(8, 2))
        self.name_var = tk.StringVar(value=local_player_name())
        self.name_entry = tk.Entry(
            body, textvariable=self.name_var, bg="#131313", fg=TEXT,
            insertbackground=TEXT, relief="flat", font=ui_font(12),
        )
        self.name_entry.pack(fill="x", ipady=6)

        row = tk.Frame(body, bg=PANEL)
        row.pack(fill="x", pady=(12, 2))
        tk.Label(row, text="Код комнаты", bg=PANEL, fg=MUTED,
                 font=ui_font(10)).pack(side="left")
        self.code_var = tk.StringVar()
        self.code_entry = tk.Entry(
            row, textvariable=self.code_var, bg="#131313", fg=TEXT,
            insertbackground=TEXT, relief="flat", font=ui_font(14, True),
        )
        self.code_entry.pack(side="left", fill="x", expand=True,
                             padx=(10, 0), ipady=5)
        for entry in (self.name_entry, self.code_entry):
            entry.bind("<Control-c>", self._entry_copy)
            entry.bind("<Control-v>", self._entry_paste)
            entry.bind("<Control-a>", self._entry_select_all)
        self.bind("<Control-c>", lambda _e: (self._copy_code(), "break")[1])
        tk.Label(body, text="Ctrl+C — скопировать код, Ctrl+V — вставить.",
                 bg=PANEL, fg=DIM, font=ui_font(9)).pack(
            anchor="w", pady=(2, 0))

        buttons = tk.Frame(body, bg=PANEL)
        buttons.pack(fill="x", pady=(12, 6))
        RoundedButton(buttons, "СОЗДАТЬ", self._create, width=276, height=38,
                      bg=PANEL, fill=GREEN, hover=GREEN_HOVER,
                      fg=GREEN_TEXT, font=ui_font(11, True),
                      radius=9).pack(side="left")
        RoundedButton(buttons, "ВОЙТИ", self._join, width=276, height=38,
                      bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
                      font=ui_font(11, True), radius=9).pack(side="right")

        self.status_var = tk.StringVar(
            value="Создай комнату или введи код приглашения."
        )
        tk.Label(body, textvariable=self.status_var, bg=PANEL,
                 fg=YELLOW, font=ui_font(11), justify="left",
                 anchor="w", wraplength=540).pack(fill="x", pady=(8, 6))

        self.lobby = tk.Frame(body, bg=PANEL)
        self.lobby.pack(fill="x", pady=(2, 4))
        tk.Label(self.lobby, text="Игроки", bg=PANEL, fg=MUTED,
                 font=ui_font(10, True)).pack(anchor="w")
        self.players_label = tk.Label(self.lobby, text="—", bg=PANEL,
                                      fg=TEXT, font=ui_font(11),
                                      justify="left", anchor="w")
        self.players_label.pack(anchor="w", pady=(2, 4))

        self.pending_frame = tk.Frame(body, bg=PANEL)
        self.pending_frame.pack(fill="x", pady=(4, 4))

        self.start_btn = RoundedButton(
            body, "НАЧАТЬ ИГРУ", self._start, width=560, height=40,
            bg=PANEL, fill=YELLOW, hover=YELLOW_HOVER, fg="#161400",
            font=ui_font(11, True), radius=9,
            disabled_fill="#2a2820", disabled_fg="#6b6658",
        )
        self.start_btn.pack(pady=(6, 8))
        self.start_btn.set_enabled(False)

        self.copy_btn = RoundedButton(
            body, "КОПИРОВАТЬ КОД", self._copy_code, width=560, height=34,
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(10, True), radius=8,
        )
        self.copy_btn.pack()
        self.copy_btn.set_enabled(False)

        tk.Label(body,
                 text="Трафик идёт через публичный MQTT-релей; "
                      "ходы зашифрованы E2E. Аккаунты не нужны.",
                 bg=PANEL, fg=DIM, font=ui_font(9), wraplength=540,
                 justify="left").pack(anchor="w", pady=(8, 0))

    # ---------- actions ----------

    def _create(self):
        if self.session is not None:
            return
        code = new_room_code()
        self.code_var.set(code)
        self._start_session(code, host=True)
        self.code_entry.selection_range(0, "end")
        self.code_entry.focus_set()

    def _join(self):
        if self.session is not None:
            return
        code = self.code_var.get().strip()
        if len(normalize_room_code(code)) < 8:
            self.status_var.set("Код комнаты слишком короткий.")
            return
        self._start_session(code, host=False)

    def _start_session(self, code, host):
        if not HAS_MQTT or not HAS_CRYPTO:
            self.status_var.set(
                "Не хватает paho-mqtt/cryptography. "
                "Установи их или используй standalone-сборку."
            )
            return
        save_player_name(self.name_var.get().strip() or "Игрок")
        self.app.clear_chat()
        self.session = NetworkSession(
            self.app, self.mode, code,
            self.name_var.get().strip() or "Игрок", host=host,
        )
        self.app.network = self.session
        self.session.connect()
        self.status_var.set(
            "Комната создана. Ждём игроков." if host
            else "Подключаемся и ждём подтверждения хоста..."
        )
        self.copy_btn.set_enabled(True)
        self._update_players(self.session.players)
        self.lift()

    def _start(self):
        if self.session is not None:
            self.session.start_game()

    def _copy_code(self):
        code = format_room_code(self.code_var.get())
        if code:
            try:
                self.clipboard_clear()
                self.clipboard_append(code)
                self.update()
                self.status_var.set(
                    "Код скопирован. Вставь его через Ctrl+V."
                )
            except tk.TclError:
                pass

    def _entry_copy(self, event):
        widget = event.widget
        try:
            selected = widget.selection_get()
        except tk.TclError:
            selected = (self.code_var.get()
                        if widget is self.code_entry else "")
        if selected:
            try:
                self.clipboard_clear()
                self.clipboard_append(selected)
                self.update()
                self.status_var.set("Скопировано в буфер обмена.")
            except tk.TclError:
                pass
        return "break"

    def _entry_paste(self, event):
        widget = event.widget
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return "break"
        if widget is self.code_entry:
            widget.delete(0, "end")
            widget.insert(0, format_room_code(text))
        else:
            widget.insert("insert", text)
        return "break"

    @staticmethod
    def _entry_select_all(event):
        event.widget.selection_range(0, "end")
        event.widget.icursor("end")
        return "break"

    def handle_event(self, data):
        kind = data.get("kind")
        if kind == "connected":
            self.status_var.set("Подключено. Ждём ответа...")
        elif kind == "pending":
            self._add_pending(data.get("pub"), data.get("name", "Игрок"))
        elif kind == "lobby":
            players = data.get("players") or []
            self.session.players = players
            self._update_players(players)
        elif kind == "start":
            self._update_players(data.get("players") or [])
            self.status_var.set("Игра начинается...")
            self.close(keep_session=True)
        elif kind == "reject":
            if data.get("to") in (self.session.pub_b64, None):
                self.status_var.set(data.get("message", "Отклонено."))
        elif kind == "disconnected":
            self.status_var.set("Соединение потеряно. Переподключение...")
        elif kind == "error":
            self.status_var.set(data.get("message", "Ошибка сети"))
        elif kind == "leave":
            self.status_var.set("Игрок вышел.")

    def _update_players(self, players):
        colors = list(self.session.color_order) if self.session else (
            ["w", "b"] if self.mode == "2p" else list(FOUR_COLORS))
        lines = []
        for i, item in enumerate(players):
            name = item.get("name", "?")
            color = item.get("color") or (colors[i] if i < len(colors)
                                          else "?")
            color_name = ("Белые" if color == "w" else "Чёрные") \
                if self.mode == "2p" else FOUR_NAMES.get(color, color)
            marker = " (вы)" if self.session and item.get("pub") == \
                self.session.pub_b64 else ""
            lines.append(f"• {name}{marker} — {color_name}")
        self.players_label.configure(text="\n".join(lines) or "—")
        seats = self.session.seats_count if self.session else 2
        if self.session and self.session.host:
            self.start_btn.set_enabled(len(players) >= seats)
        elif self.session and any(item.get("pub") == self.session.pub_b64
                                  for item in players):
            self.status_var.set("Принят. Ждём, когда хост начнёт игру.")

    def _add_pending(self, pub, name):
        if pub in self._pending_rows:
            return
        row = tk.Frame(self.pending_frame, bg=PANEL_2)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=f"Запрос: {name}", bg=PANEL_2, fg=TEXT,
                 font=ui_font(10)).pack(side="left", padx=8)
        RoundedButton(row, "ПРИНЯТЬ",
                      lambda p=pub: self._accept(p), width=100, height=26,
                      bg=PANEL_2, fill=GREEN, hover=GREEN_HOVER,
                      fg=GREEN_TEXT, font=ui_font(9, True),
                      radius=6).pack(side="right", padx=4)
        RoundedButton(row, "ОТКЛОНИТЬ",
                      lambda p=pub: self._reject(p), width=100, height=26,
                      bg=PANEL_2, fill="#3a3733", hover="#4a4742",
                      fg=TEXT, font=ui_font(9, True), radius=6).pack(
            side="right", padx=4)
        self._pending_rows[pub] = row

    def _accept(self, pub):
        if self.session:
            self.session.accept(pub)
        row = self._pending_rows.pop(pub, None)
        if row:
            row.destroy()

    def _reject(self, pub):
        if self.session:
            self.session.reject(pub)
        row = self._pending_rows.pop(pub, None)
        if row:
            row.destroy()

    def close(self, keep_session=False):
        if self.session is not None and not keep_session:
            self.session.close()
            if self.app.network is self.session:
                self.app.network = None
        self.app._network_overlay = None
        try:
            self.destroy()
        except tk.TclError:
            pass


class NetworkChatOverlay(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Чат комнаты")
        self.configure(bg=ROOT_BG)
        self.geometry("420x560")
        self.resizable(False, False)
        try:
            self.attributes("-topmost", True)
            if self.tk.call("tk", "windowingsystem") == "x11":
                self.attributes("-type", "dialog")
        except tk.TclError:
            pass
        self.transient(app.root)
        self.protocol("WM_DELETE_WINDOW", self.close)
        card = tk.Frame(self, bg=PANEL, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=12, pady=12)
        top = tk.Frame(card, bg=PANEL)
        top.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(top, text="ЧАТ КОМНАТЫ", bg=PANEL, fg=TEXT,
                 font=ui_font(14, True)).pack(side="left")
        RoundedButton(top, "×", self.close, width=30, height=30,
                      bg=PANEL, fill="#33312d", hover="#45423e",
                      fg=TEXT, font=ui_font(15), radius=7).pack(
            side="right")
        self.panel = ChatPanel(card, app)
        self.panel.pack(fill="both", expand=True, padx=8,
                        pady=(4, 8))
        self.lift()

    def close(self):
        if self.app._network_chat_overlay is self:
            self.app._network_chat_overlay = None
        try:
            self.destroy()
        except tk.TclError:
            pass


class NetworkStatusOverlay(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Сетевая игра")
        self.configure(bg=ROOT_BG)
        self.geometry("500x360")
        self.resizable(False, False)
        try:
            self.attributes("-topmost", True)
            if self.tk.call("tk", "windowingsystem") == "x11":
                self.attributes("-type", "dialog")
        except tk.TclError:
            pass
        self.transient(app.root)
        self._build()
        self.lift()

    def _build(self):
        card = tk.Frame(self, bg=PANEL, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        session = self.app.network
        tk.Label(card, text="СЕТЕВАЯ ИГРА", bg=PANEL, fg=TEXT,
                 font=ui_font(20, True)).pack(anchor="w", padx=18,
                                              pady=(14, 2))
        tk.Label(card, text="Комната", bg=PANEL, fg=MUTED,
                 font=ui_font(10)).pack(anchor="w", padx=18, pady=(10, 0))
        tk.Label(card, text=session.code if session else "—", bg=PANEL,
                 fg=YELLOW, font=ui_font(16, True)).pack(anchor="w",
                                                          padx=18)
        colors = list(session.color_order) if session else (
            ["w", "b"] if self.mode == "2p" else list(FOUR_COLORS))
        lines = []
        for i, item in enumerate(session.players if session else []):
            color = item.get("color") or (colors[i] if i < len(colors)
                                          else "?")
            label = ("Белые" if color == "w" else "Чёрные") \
                if session and session.mode == "2p" \
                else FOUR_NAMES.get(color, color)
            lines.append(f"• {item.get('name', '?')} — {label}")
        tk.Label(card, text="\n".join(lines) or "—", bg=PANEL, fg=TEXT,
                 font=ui_font(11), justify="left").pack(anchor="w",
                                                        padx=18,
                                                        pady=(8, 4))
        if session:
            tk.Label(card, text=f"Ваш цвет: "
                               f"{'белые' if session.my_color == 'w' else 'чёрные'}"
                               if session.mode == "2p" else
                               f"Ваш цвет: {FOUR_NAMES.get(session.my_color, '?')}",
                     bg=PANEL, fg=GREEN, font=ui_font(10, True)).pack(
                anchor="w", padx=18)
        tk.Label(card, text="Связь через публичный MQTT-релей, "
                            "ходы зашифрованы E2E.",
                 bg=PANEL, fg=DIM, font=ui_font(9)).pack(anchor="w",
                                                         padx=18,
                                                         pady=(10, 0))
        RoundedButton(
            card, "ВЫЙТИ ИЗ СЕТИ", self._leave, width=440, height=38,
            bg=PANEL, fill=RED, hover="#f06a5e", fg="#ffffff",
            font=ui_font(11, True), radius=9,
        ).pack(pady=(14, 4))
        row = tk.Frame(card, bg=PANEL)
        row.pack()
        RoundedButton(
            row, "ЧАТ", self.app.open_chat, width=210, height=32,
            bg=PANEL, fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(10, True), radius=8,
        ).pack(side="left", padx=(0, 8))
        RoundedButton(
            row, "ЗАКРЫТЬ", self._close_only, width=210, height=32,
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(10, True), radius=8,
        ).pack(side="left")

    def _leave(self):
        self.app.close_network()
        self._close_only()

    def _close_only(self):
        if self.app._network_overlay is self:
            self.app._network_overlay = None
        try:
            self.destroy()
        except tk.TclError:
            pass

    def close(self):
        self._close_only()


# ============================================================
# FOUR-PLAYER WINDOW
# ============================================================

class FourPlayerWindow(tk.Frame):
    """Four-player screen, shown as an in-window overlay like the editor."""

    def __init__(self, app):
        super().__init__(app.root, bg=ROOT_BG)
        self.app = app
        self.settings = app.settings
        self.game = FourPlayerGame(self.settings.four_map)
        self._apply_settings()
        self.selected = None
        self._destinations = set()
        self._animating = False
        self._anim_hide = set()
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_pick_after = None
        self._drag_return_after = None
        self._drag_scale = 1.0
        self._drag_pos = None
        self._pending_drop = None
        self._result_frame = None
        self.network = None
        self.my_color = None
        self._map_picker = None
        self.player_skins = {color: app.skin
                             for color in ("R", "B", "Y", "G", "P")}
        self._win_w = max(1000, app.root.winfo_width())
        self._win_h = max(720, app.root.winfo_height())
        self._resize_after = None

        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.bind("<Configure>", self._on_resize)
        self._build()
        self.refresh()
        self.lift()
        self.focus_set()

    def _apply_settings(self):
        self.game.auto_queen = bool(self.settings.four_auto_queen)
        self.game.points_enabled = bool(self.settings.four_points)
        self.game.castling_enabled = bool(self.settings.four_castling)
        self.game.double_pawn = bool(self.settings.four_double_pawn)
        self.game.en_passant_enabled = bool(self.settings.four_en_passant)

    # ---------- layout ----------

    def _build(self):
        header = tk.Frame(self, bg=ROOT_BG, height=64)
        header.pack(fill="x", padx=18, pady=(10, 0))
        header.pack_propagate(False)
        title = tk.Frame(header, bg=ROOT_BG)
        title.pack(side="left")
        self.title_label = tk.Label(
            title, text="4 PLAYER CHESS", bg=ROOT_BG, fg=TEXT,
            font=ui_font(24, True),
        )
        self.title_label.pack(anchor="w")
        self.subtitle = tk.Label(
            title, text="", bg=ROOT_BG, fg=GREEN,
            font=ui_font(10, True),
        )
        self.subtitle.pack(anchor="w")
        RoundedButton(
            header, "×", self.close, width=40, height=40, bg=ROOT_BG,
            fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(20), radius=10,
        ).pack(side="right")

        body = tk.Frame(self, bg=ROOT_BG)
        body.pack(fill="both", expand=True, padx=18, pady=(10, 16))

        self._layout_geometry()
        board_w, board_h = self.board_w, self.board_h
        side_w, content_h = self._side_w, self._content_h
        self._content = tk.Frame(
            body, bg=ROOT_BG, width=board_w + 16 + side_w,
            height=content_h,
        )
        self._content.place(relx=0.5, rely=0.5, anchor="center")
        board_wrap = tk.Frame(self._content, bg=ROOT_BG, width=board_w,
                              height=content_h)
        board_wrap.pack(side="left", fill="y")
        board_wrap.pack_propagate(False)
        self.canvas = tk.Canvas(board_wrap, width=board_w,
                                height=board_h, bg=ROOT_BG,
                                highlightthickness=0, bd=0)
        self.canvas.pack(expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self.side = tk.Frame(self._content, bg=PANEL, width=side_w,
                             height=content_h)
        self.side.pack(side="left", fill="y", padx=(16, 0))
        self.side.pack_propagate(False)

        tk.Label(self.side, text="СТОЛ", bg=PANEL, fg=MUTED,
                 font=ui_font(10, True)).pack(anchor="w", padx=14,
                                              pady=(12, 4))
        self.player_rows = {}
        self._build_player_rows()

        self.status = tk.Label(self.side, text="", bg=PANEL, fg=TEXT,
                               font=ui_font(12, True), justify="left",
                               anchor="w", wraplength=max(220, side_w - 28))
        self.status.pack(fill="x", padx=14, pady=(10, 4))

        controls = tk.Frame(self.side, bg=PANEL)
        controls.pack(fill="x", padx=12, pady=(4, 0))
        self.map_btn = RoundedButton(
            controls, "", self._open_map_picker, width=292, height=32,
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(10, True), radius=8,
        )
        self.map_btn.pack()

        toggles = tk.Frame(self.side, bg=PANEL)
        toggles.pack(fill="x", padx=12, pady=(8, 0))
        self._toggle(toggles, "Авто-ферзь", self.settings.four_auto_queen,
                     self._set_auto_queen)
        self._toggle(toggles, "Очки", self.settings.four_points,
                     self._set_points)
        self._toggle(toggles, "Рокировка", self.settings.four_castling,
                     self._set_castling)
        self._toggle(toggles, "Двойной ход пешки",
                     self.settings.four_double_pawn, self._set_double)
        self._toggle(toggles, "Взятие на проходе",
                     self.settings.four_en_passant, self._set_ep)

        buttons = tk.Frame(self.side, bg=PANEL)
        buttons.pack(side="bottom", fill="x", padx=12, pady=12)
        RoundedButton(
            buttons, "НОВАЯ ПАРТИЯ", self.new_game, width=292, height=40,
            bg=PANEL, fill=GREEN, hover=GREEN_HOVER, fg=GREEN_TEXT,
            font=ui_font(11, True), radius=9,
        ).pack()
        RoundedButton(
            buttons, "СЕТЕВАЯ ИГРА", self.open_network, width=292, height=38,
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(10, True), radius=9,
        ).pack(pady=(6, 0))

    def _on_resize(self, event):
        if event.widget is not self:
            return
        width = max(1000, event.width)
        height = max(720, event.height)
        if (width, height) == (self._win_w, self._win_h):
            return
        self._win_w, self._win_h = width, height
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.after(140, self._apply_resize)

    def _apply_resize(self):
        self._resize_after = None
        if self._map_picker is not None:
            self._close_map_picker()
        self._rebuild_ui()

    def _layout_geometry(self):
        rows = max(1, self.game.rows)
        cols = max(1, self.game.cols)
        avail_w = max(420, self._win_w - 360)
        avail_h = max(420, self._win_h - 120)
        cell = max(16.0, min(avail_w / cols, avail_h / rows))
        board_w = max(1, int(round(cell * cols)))
        board_h = max(1, int(round(cell * rows)))
        side_w = max(300, min(380, self._win_w - board_w - 80))
        content_h = max(board_h, min(avail_h, 660))
        self.cell = cell
        self.board_w = board_w
        self.board_h = board_h
        self.board_px = max(board_w, board_h)
        self._side_w = side_w
        self._content_h = content_h

    def _build_player_rows(self):
        compact = len(self.game.colors) > 4
        row_h = 46 if compact else 54
        for color in self.game.colors:
            row = tk.Frame(self.side, bg=PANEL_2, height=row_h)
            row.pack(fill="x", padx=12, pady=3)
            row.pack_propagate(False)
            swatch = tk.Frame(row, bg=FOUR_HEX[color], width=6)
            swatch.pack(side="left", fill="y")
            info = tk.Frame(row, bg=PANEL_2)
            info.pack(side="left", fill="both", expand=True,
                      padx=10, pady=(4 if compact else 5))
            name = tk.Label(info, text=FOUR_NAMES[color], bg=PANEL_2,
                            fg=TEXT, font=ui_font(12 if compact else 13, True))
            name.pack(anchor="w")
            state = tk.Label(info, text="", bg=PANEL_2, fg=MUTED,
                             font=ui_font(9))
            state.pack(anchor="w")
            points = tk.Label(row, text="0", bg=PANEL_2, fg=YELLOW,
                              font=ui_font(14 if compact else 15, True))
            points.pack(side="right", padx=(0, 12))
            avatar = tk.Canvas(row, width=28, height=28, bg=PANEL_2,
                               highlightthickness=0, bd=0)
            avatar.pack(side="right", padx=(0, 2))
            self.player_rows[color] = {
                "row": row, "swatch": swatch, "info": info,
                "name": name, "state": state, "points": points,
                "avatar": avatar,
            }

    def _rebuild_ui(self):
        self._dismiss_result()
        self._close_map_picker()
        self._animating = False
        self._anim_hide = set()
        for child in self.winfo_children():
            child.destroy()
        self.player_rows = {}
        self._build()
        self.refresh()

    def _toggle(self, parent, text, value, command):
        compact = len(self.game.colors) > 4
        row = tk.Frame(parent, bg=PANEL, height=28 if compact else 32)
        row.pack(fill="x")
        row.pack_propagate(False)
        tk.Label(row, text=text, bg=PANEL, fg=TEXT,
                 font=ui_font(9 if compact else 10)).pack(side="left")
        Toggle(row, value, command, PANEL, scale=0.80 if compact else 0.86
               ).pack(side="right")

    # ---------- map picker ----------

    def _host_can_change(self):
        if self.network is not None and self.my_color != "R":
            self.app.toast("Настройки меняет хост (красные)", YELLOW)
            return False
        return True

    def _open_map_picker(self):
        if self._map_picker is not None:
            return
        if not self._host_can_change():
            return
        if self.network is not None:
            self.app.toast("Карту выбирают до создания комнаты", YELLOW)
            return
        overlay = tk.Frame(self, bg="#0d0d0c")
        overlay.place(x=0, y=0, relwidth=1, relheight=1)
        overlay.lift()
        self._map_picker = overlay
        card = tk.Frame(overlay, bg=PANEL,
                        highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center",
                   width=min(940, self._win_w - 40),
                   height=min(640, self._win_h - 30))
        header = tk.Frame(card, bg=PANEL, height=58)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="ВЫБОР КАРТЫ", bg=PANEL, fg=TEXT,
                 font=ui_font(18, True)).pack(side="left", padx=22)
        tk.Label(header, text="FFA · карта меняет стол и число армий",
                 bg=PANEL, fg=MUTED, font=ui_font(10)).pack(
            side="left", padx=8)
        RoundedButton(
            header, "×", self._close_map_picker, width=32, height=32,
            bg=PANEL, fill="#33312d", hover="#45423e", fg=TEXT,
            font=ui_font(18), radius=8,
        ).pack(side="right", padx=16)
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x")
        body = tk.Frame(card, bg=PANEL)
        body.pack(fill="both", expand=True, padx=18, pady=10)
        for group, title in (("3", "3 ИГРОКА"),
                             ("4", "4 ИГРОКА"),
                             ("5", "5 ИГРОКОВ")):
            items = [(vid, v) for vid, v in FOUR_VARIANTS.items()
                     if v["players"] == int(group)]
            if not items:
                continue
            tk.Label(body, text=title, bg=PANEL, fg=GREEN,
                     font=ui_font(10, True)).pack(anchor="w", pady=(4, 2))
            grid = tk.Frame(body, bg=PANEL)
            grid.pack(fill="x")
            for idx, (vid, v) in enumerate(items):
                active = vid == self.game.variant
                RoundedButton(
                    grid, v["label"], lambda name=vid: self._select_map(name),
                    width=280, height=36, bg=PANEL,
                    fill="#355126" if active else "#33312d",
                    hover="#456b32" if active else "#45423e",
                    fg=GREEN if active else TEXT,
                    font=ui_font(9, True), radius=7,
                ).grid(row=idx // 3, column=idx % 3, padx=4, pady=3)

    def _close_map_picker(self):
        if self._map_picker is not None:
            try:
                self._map_picker.destroy()
            except tk.TclError:
                pass
            self._map_picker = None

    def _select_map(self, variant):
        if variant not in FOUR_VARIANTS:
            return
        if self.network is not None:
            self.app.toast("Карту выбирают до создания комнаты", YELLOW)
            return
        self.settings.four_map = variant
        self._close_map_picker()
        self.new_game()
        self.app.on_settings_changed()

    def _set_auto_queen(self, value):
        if not self._host_can_change():
            return
        self.settings.four_auto_queen = bool(value)
        self.game.auto_queen = bool(value)
        self.app.on_settings_changed()

    def _set_points(self, value):
        if not self._host_can_change():
            return
        self.settings.four_points = bool(value)
        self.game.points_enabled = bool(value)
        self.refresh()
        self.app.on_settings_changed()

    def _set_castling(self, value):
        if not self._host_can_change():
            return
        self.settings.four_castling = bool(value)
        self.game.castling_enabled = bool(value)
        self.app.on_settings_changed()

    def _set_double(self, value):
        if not self._host_can_change():
            return
        self.settings.four_double_pawn = bool(value)
        self.game.double_pawn = bool(value)
        self.app.on_settings_changed()

    def _set_ep(self, value):
        if not self._host_can_change():
            return
        self.settings.four_en_passant = bool(value)
        self.game.en_passant_enabled = bool(value)
        self.app.on_settings_changed()

    # ---------- game ----------

    def new_game(self):
        if self.network is not None and self.my_color != "R":
            self.app.toast("Новую партию начинает хост (красные)", YELLOW)
            return
        self._dismiss_result()
        old = (self.game.rows, self.game.cols, tuple(self.game.colors))
        self.game = FourPlayerGame(self.settings.four_map)
        self._apply_settings()
        self.selected = None
        self._destinations = set()
        self._anim_hide = set()
        new = (self.game.rows, self.game.cols, tuple(self.game.colors))
        if new != old:
            self._rebuild_ui()
        else:
            self.cell = self.board_w / float(self.game.cols)
            self.refresh()
        if self.network is not None:
            self.app.broadcast_network_state(
                self.game.to_state(), {"new_game": True},
            )

    def _on_click(self, event):
        if self._animating or self.game.game_over or self._blocked():
            return
        c = int(event.x // self.cell)
        r = int(event.y // self.cell)
        if not self.game.inside(r, c):
            return
        if self.network is not None and self.my_color is not None \
                and self.game.current() != self.my_color:
            return
        cell = self.game.board[r][c]
        owner = self.game.owner(cell)
        if self.selected is None:
            if owner == self.game.current() and owner in self.game.active:
                self.selected = (r, c)
                self._destinations = {
                    (m[2], m[3]) for m in self.game.legal_moves()
                    if m[0] == r and m[1] == c
                }
                self._begin_drag(event, r, c)
                self.refresh()
            return
        if owner == self.game.current() and owner in self.game.active:
            self.selected = (r, c)
            self._destinations = {
                (m[2], m[3]) for m in self.game.legal_moves()
                if m[0] == r and m[1] == c
            }
            self._begin_drag(event, r, c)
            self.refresh()
            return
        available = [
            m for m in self.game.legal_moves()
            if m[0] == self.selected[0] and m[1] == self.selected[1]
            and m[2] == r and m[3] == c
        ]
        if not available:
            self.selected = None
            self._destinations = set()
            self.refresh()
            return
        self._execute_move(available[0])

    def _blocked(self):
        a = self.app
        return bool(a._upgrader or a._settings_overlay or a._import_overlay
                    or a._editor or a._network_overlay
                    or a._promotion is not None)

    def _drag_style(self):
        pack = getattr(self.settings, "animation_pack", "chesscom")
        if pack == "duolingo":
            return 1.18, 210, "back"
        if pack == "park":
            return 1.24, 160, "quad"
        return 1.10, 120, "cubic"

    def _cancel_drag_anim(self):
        for attr in ("_drag_pick_after", "_drag_return_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _begin_drag(self, event, r, c):
        self._cancel_drag_anim()
        self._drag_origin = (event.x, event.y)
        self._drag_cell = (r, c)
        self._drag_active = False
        self._drag_hide = set()
        self._drag_scale = 1.0
        self._drag_pos = (event.x, event.y)

    def _cancel_drag(self, redraw=True):
        self._cancel_drag_anim()
        try:
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
        except (AttributeError, tk.TclError):
            pass
        had = self._drag_active
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_scale = 1.0
        self._drag_pos = None
        self.canvas.configure(cursor="")
        if redraw and had:
            self.refresh()

    def _drag_ghost(self, x, y, scale=None):
        if self._drag_cell is None:
            return
        r, c = self._drag_cell
        piece = self.game.board[r][c]
        if piece == ".":
            return
        if scale is None:
            scale = self._drag_scale
        owner = self.game.owner(piece)
        kind = self.game.kind(piece)
        color = FOUR_HEX.get(owner, "#ffffff")
        if owner not in self.game.active:
            color = "#8a857d"
        base = max(14, int(self.cell * 0.72))
        size = max(8, int(round(base * scale)))
        self.canvas.delete("drag_shadow")
        self.canvas.delete("drag_piece")
        sw = max(8.0, size * 0.78)
        sh = max(4.0, size * 0.30)
        sy = y + size * 0.31
        for k, stipple in ((1.00, "gray12"), (0.70, "gray25"),
                           (0.42, "gray50")):
            self.canvas.create_oval(
                x - sw * k / 2, sy - sh * k / 2,
                x + sw * k / 2, sy + sh * k / 2,
                fill="#000000", outline="", stipple=stipple,
                tags=("drag_shadow",),
            )
        skin = self.player_skins.get(owner, self.app.skin)
        skin.draw_colored(self.canvas, x, y, kind, size, color,
                          tags=("drag_piece",))
        self.canvas.tag_raise("drag_piece")

    def _start_drag_pickup(self):
        if not getattr(self.settings, "animations_enabled", True):
            self._drag_scale = 1.0
            return
        if self._drag_pick_after is not None:
            return
        target, duration, easing = self._drag_style()
        frames = max(1, int(duration / 16))
        step = [0]

        def tick():
            self._drag_pick_after = None
            if self._drag_origin is None or not self._drag_active:
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            self._drag_scale = 1.0 + (target - 1.0) * self.app._ease(t, easing)
            if self._drag_pos is not None:
                self._drag_ghost(*self._drag_pos)
            if t < 1.0:
                self._drag_pick_after = self.after(16, tick)

        self._drag_pick_after = self.after(0, tick)

    def _on_drag(self, event):
        if self._drag_origin is None or self._animating:
            return
        if self.game.game_over or self._blocked():
            self._cancel_drag()
            return
        dx = event.x - self._drag_origin[0]
        dy = event.y - self._drag_origin[1]
        if not self._drag_active:
            if dx * dx + dy * dy < 36:
                return
            self._drag_active = True
            self._drag_scale = 1.0
            self._drag_hide = {self._drag_cell}
            self.refresh()
            self._start_drag_pickup()
        r, c = self._drag_cell
        piece = self.game.board[r][c]
        if piece == ".":
            return
        self._drag_pos = (event.x, event.y)
        if self._drag_pick_after is None:
            self._drag_ghost(event.x, event.y)
        self.canvas.configure(cursor="fleur")

    def _on_release(self, event):
        if self._drag_origin is None:
            return
        active = self._drag_active
        origin = self._drag_cell
        drop = (event.x, event.y)
        scale = self._drag_scale
        self._cancel_drag_anim()
        try:
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
        except (AttributeError, tk.TclError):
            pass
        self._drag_origin = None
        self._drag_cell = None
        self._drag_active = False
        self._drag_hide = set()
        self._drag_pos = None
        self.canvas.configure(cursor="")
        if not active or origin is None or self.selected is None:
            return
        c = int(event.x // self.cell)
        r = int(event.y // self.cell)
        if self.game.inside(r, c):
            available = [
                m for m in self.game.legal_moves()
                if m[0] == origin[0] and m[1] == origin[1]
                and m[2] == r and m[3] == c
            ]
            if available:
                self._pending_drop = (drop[0], drop[1], scale)
                self._execute_move(available[0])
                return
        if (self.settings.animations_enabled
                and getattr(self.settings, "animation_ms", 0) > 0):
            self._animate_drag_return(origin, drop, scale)
        else:
            self.refresh()

    def _animate_drag_return(self, cell, from_pos, scale):
        r, c = cell
        piece = self.game.board[r][c]
        if piece == ".":
            self.refresh()
            return
        pack = getattr(self.settings, "animation_pack", "chesscom")
        if pack == "duolingo":
            duration, easing = 230, "back"
        elif pack == "park":
            duration, easing = 170, "quad"
        else:
            duration, easing = 160, "cubic"
        frames = max(1, int(duration / 16))
        step = [0]
        x0, y0 = from_pos
        x1 = c * self.cell + self.cell / 2
        y1 = r * self.cell + self.cell / 2
        self._drag_cell = cell
        self._drag_hide = {cell}
        self._animating = True
        self.refresh()

        def tick():
            self._drag_return_after = None
            try:
                if not self.canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            eased = self.app._ease(t, easing)
            now = 1.0 + (scale - 1.0) * (1.0 - eased)
            self._drag_ghost(x0 + (x1 - x0) * eased,
                             y0 + (y1 - y0) * eased, max(0.75, now))
            if t < 1.0:
                self._drag_return_after = self.after(16, tick)
                return
            self.canvas.delete("drag_piece")
            self.canvas.delete("drag_shadow")
            self._drag_cell = None
            self._drag_hide = set()
            self._drag_scale = 1.0
            self._animating = False
            self.refresh()

        self._drag_return_after = self.after(0, tick)

    def _on_leave(self, _event):
        if self._drag_origin is not None:
            self._cancel_drag()
        else:
            self.canvas.configure(cursor="")

    def _on_motion(self, event):
        if self._drag_active:
            self.canvas.configure(cursor="fleur")
            return
        if self.game.game_over:
            self.canvas.configure(cursor="")
            return
        c = int(event.x // self.cell)
        r = int(event.y // self.cell)
        if not self.game.inside(r, c):
            self.canvas.configure(cursor="")
            return
        owner = self.game.owner(self.game.board[r][c])
        clickable = (owner == self.game.current()
                     and owner in self.game.active) or (r, c) in self._destinations
        self.canvas.configure(cursor="hand2" if clickable else "")

    def _execute_move(self, move):
        if self._animating:
            return
        if self.network is not None and self.my_color \
                and self.game.current() != self.my_color:
            self._pending_drop = None
            return
        r, c, nr, nc, special = move
        piece = self.game.board[r][c]
        target = self.game.board[nr][nc]
        captured_cell = target
        if special == "ep":
            cap = self.game.en_passant_capture
            if cap is None:
                dr, dc = self.game._pawn_dir(self.game.owner(piece))
                cap = (nr - dr, nc - dc)
            captured_cell = self.game.board[cap[0]][cap[1]]
        animating = (self.settings.animations_enabled
                     and self.settings.animation_ms > 0)
        if animating:
            self._animate_move(move, piece, captured_cell)
        info = self.game.make_move(move)
        if info is None:
            self._pending_drop = None
            self._animating = False
            self._anim_hide = set()
            self.canvas.delete("anim_piece")
            self.canvas.delete("anim_victim")
            self.app.sound.play("illegal")
            self.refresh()
            return
        self.selected = None
        self._destinations = set()
        self._play_move_sound(info)
        if not animating:
            self._pending_drop = None
            self.refresh()
        if self.network is not None:
            try:
                self.network.broadcast_state(self.game.to_state(), info)
            except Exception:
                pass
        if self.game.game_over:
            self.after(380, self._show_result)

    def _play_move_sound(self, info):
        snd = self.app.sound
        if info.get("promoted"):
            snd.play("promote")
        elif info.get("castle"):
            snd.play("castle")
        elif info.get("captured"):
            snd.play("capture")
        else:
            snd.play("move")
        if self.game.game_over:
            if self.my_color:
                if self.game.winner == self.my_color:
                    snd.play("win")
                elif self.game.result == "draw":
                    snd.play("draw")
                else:
                    snd.play("lose")
            elif self.game.winner:
                snd.play("win")
            else:
                snd.play("draw")
        elif self.game.check:
            snd.play("check")

    def _animate_move(self, move, piece, captured_cell):
        drop = self._pending_drop
        self._pending_drop = None
        r, c, nr, nc, special = move
        owner = self.game.owner(piece)
        kind = self.game.kind(piece)
        color = FOUR_HEX.get(owner, "#ffffff")
        self._anim_hide = {(r, c), (nr, nc)}
        victim_square = None
        if captured_cell not in (None, "."):
            if special == "ep":
                victim_square = self.game.en_passant_capture
                if victim_square is None:
                    dr, dc = self.game._pawn_dir(owner)
                    victim_square = (nr - dr, nc - dc)
            else:
                victim_square = (nr, nc)
            self._anim_hide.add(victim_square)
        if special == "castle":
            rook_from, rook_to = self.game._castle_rook_coords(
                owner, r, c, nr, nc,
            )
            self._anim_hide |= {rook_from, rook_to}
        self.refresh()
        self._animating = True
        size = max(14, int(self.cell * 0.72))
        start_scale = 1.0
        if drop is not None and len(drop) >= 2:
            x0, y0 = drop[0], drop[1]
            if len(drop) > 2:
                start_scale = max(1.0, float(drop[2]))
        else:
            x0 = c * self.cell + self.cell / 2
            y0 = r * self.cell + self.cell / 2
        x1 = nc * self.cell + self.cell / 2
        y1 = nr * self.cell + self.cell / 2
        shadow_w = size * 0.66 if drop is not None else 0.0
        shadow_h = size * 0.24 if drop is not None else 0.0
        if drop is not None:
            sy = y0 + size * 0.33
            self.canvas.create_oval(
                x0 - shadow_w / 2, sy - shadow_h / 2,
                x0 + shadow_w / 2, sy + shadow_h / 2,
                fill="#000000", outline="", stipple="gray12",
                tags=("anim_shadow",),
            )
        if victim_square is not None:
            v_owner = self.game.owner(captured_cell)
            v_kind = self.game.kind(captured_cell)
            v_color = (FOUR_HEX.get(v_owner, "#ffffff")
                       if v_owner in self.game.active else "#8a857d")
            v_skin = self.player_skins.get(v_owner, self.app.skin)
            v_skin.draw_colored(
                self.canvas,
                victim_square[1] * self.cell + self.cell / 2,
                victim_square[0] * self.cell + self.cell / 2,
                v_kind, size, v_color, tags=("anim_victim",),
            )
        skin = self.player_skins.get(owner, self.app.skin)
        skin.draw_colored(self.canvas, x0, y0, kind,
                          max(8, int(round(size * start_scale))), color,
                          tags=("anim_piece",))
        duration, easing = self.app._animation_params()
        frames = max(1, int(duration / 16))
        step = [0]

        def tick():
            if not self.winfo_exists():
                return
            step[0] += 1
            t = min(1.0, step[0] / frames)
            eased = self.app._ease(t, easing)
            px = x0 + (x1 - x0) * eased
            py = y0 + (y1 - y0) * eased
            if drop is not None:
                sy = py + size * 0.33
                self.canvas.coords(
                    "anim_shadow", px - shadow_w / 2, sy - shadow_h / 2,
                    px + shadow_w / 2, sy + shadow_h / 2,
                )
            if abs(start_scale - 1.0) > 0.001:
                now = 1.0 + (start_scale - 1.0) * (1.0 - eased)
                self.canvas.delete("anim_piece")
                skin.draw_colored(
                    self.canvas, px, py, kind,
                    max(8, int(round(size * max(0.75, now)))),
                    color, tags=("anim_piece",),
                )
            else:
                self.canvas.coords("anim_piece", px, py)
            if t < 1.0:
                self.after(16, tick)
            else:
                self.canvas.delete("anim_piece")
                self.canvas.delete("anim_victim")
                self.canvas.delete("anim_shadow")
                self._animating = False
                self._anim_hide = set()
                self.refresh()

        self.after(16, tick)

    # ---------- draw ----------

    def refresh(self):
        self._draw_board()
        self._update_panels()

    def _draw_board(self):
        c = self.canvas
        c.delete("all")
        rows, cols = self.game.rows, self.game.cols
        cell = self.cell
        light_sq, dark_sq = self.app.skin.board
        for r in range(rows):
            for cc in range(cols):
                if not self.game.inside(r, cc):
                    continue
                x = cc * cell
                y = r * cell
                base = light_sq if (r + cc) % 2 == 0 else dark_sq
                for seat in self.game.seats:
                    if (r, cc) in seat["home"]:
                        base = blend(base, FOUR_HEX[seat["color"]], 0.10)
                        break
                c.create_rectangle(x, y, x + cell, y + cell,
                                   fill=base, outline="", tags=("square",))
        if self.game.last_move:
            for r, cc in self.game.last_move:
                if self.game.inside(r, cc):
                    c.create_rectangle(cc * cell, r * cell,
                                       (cc + 1) * cell, (r + 1) * cell,
                                       fill=LAST_MOVE, outline="",
                                       stipple="gray50", tags=("last",))
        if self.selected is not None:
            r, cc = self.selected
            c.create_rectangle(cc * cell, r * cell,
                               (cc + 1) * cell, (r + 1) * cell,
                               fill=SELECTED, outline="", stipple="gray50",
                               tags=("sel",))
        for r, cc in self._destinations:
            cx = cc * cell + cell / 2
            cy = r * cell + cell / 2
            radius = max(3, cell * 0.13)
            c.create_oval(cx - radius, cy - radius,
                          cx + radius, cy + radius,
                          fill="#1d3b12", outline="", tags=("dot",))
        piece_size = max(12, int(cell * 0.72))
        for r in range(rows):
            for cc in range(cols):
                if not self.game.inside(r, cc):
                    continue
                cell_value = self.game.board[r][cc]
                if cell_value == ".":
                    continue
                if (r, cc) in self._anim_hide or (r, cc) in self._drag_hide:
                    continue
                owner = self.game.owner(cell_value)
                kind = self.game.kind(cell_value)
                active = owner in self.game.active
                color = FOUR_HEX.get(owner, "#ffffff") if active else "#8a857d"
                piece_skin = self.player_skins.get(owner, self.app.skin)
                piece_skin.draw_colored(
                    c, cc * self.cell + self.cell / 2,
                    r * self.cell + self.cell / 2, kind, piece_size,
                    color, tags=("piece",), dim=not active,
                )
        for color in self.game.check:
            king = self.game.find_king(color)
            if king and self.game.inside(*king):
                r, cc = king
                c.create_rectangle(cc * cell + 1, r * cell + 1,
                                   (cc + 1) * cell - 1,
                                   (r + 1) * cell - 1,
                                   outline=RED, width=max(2, cell * 0.06),
                                   tags=("check",))
        c.tag_raise("check")
        c.tag_raise("piece")

    def _update_panels(self):
        players = len(self.game.colors)
        self.title_label.configure(
            text=f"{players} PLAYER CHESS"
        )
        self.subtitle.configure(
            text=f"{FOUR_VARIANTS[self.game.variant]['label']} · "
                 + ("5 армий" if players > 4 else "Каждый сам за себя")
        )
        current = self.game.current()
        for color in self.game.colors:
            row = self.player_rows[color]
            active = color in self.game.active
            card_bg = "#30352a" if color == current and active else PANEL_2
            row["row"].configure(bg=card_bg)
            row["info"].configure(bg=card_bg)
            row["name"].configure(bg=card_bg, fg=TEXT if active else DIM)
            row["state"].configure(bg=card_bg)
            row["points"].configure(bg=card_bg)
            avatar = row["avatar"]
            avatar.configure(bg=card_bg)
            avatar.delete("all")
            skin = self.player_skins.get(color, self.app.skin)
            skin.draw(avatar, 15, 15, "K", 28, dim=not active)
            if not active:
                state = "выбыл"
            elif color == current:
                state = "ходит"
            else:
                state = "в игре"
            if self.network is not None:
                skin = self.player_skins.get(color)
                if skin is not None and skin.id != "classic":
                    state += " · " + skin.name
            row["state"].configure(text=state,
                                   fg=GREEN if color == current and active
                                   else MUTED)
            row["points"].configure(text=str(self.game.points[color]))
        if self.game.game_over:
            if self.game.result == "draw":
                text = "Ничья."
            elif self.game.winner:
                text = f"Победили {FOUR_NAMES[self.game.winner]}."
            else:
                text = "Партия окончена."
        elif current in self.game.check:
            text = f"{FOUR_NAMES[current]}: ШАХ! Ходят {FOUR_NAMES[current]}."
        else:
            text = f"Ходят {FOUR_NAMES[current]}."
        if self.network is not None and self.my_color:
            text += f"\nВы: {FOUR_NAMES[self.my_color]}"
        self.status.configure(text=text)
        self.map_btn.set_text("Карта: " + FOUR_VARIANTS[self.game.variant]["label"])

    def _show_result(self):
        if self.game.game_over and self._result_frame is None:
            if self.game.result == "draw":
                title = "НИЧЬЯ"
            elif self.game.winner:
                title = f"ПОБЕДА: {FOUR_NAMES[self.game.winner]}"
            else:
                title = "ПАРТИЯ ОКОНЧЕНА"
            frame = tk.Frame(self.canvas, bg=PANEL_2,
                             highlightbackground=BORDER,
                             highlightthickness=1)
            result_w = max(320, min(self.board_w - 24,
                                    int(self.board_w * 0.72)))
            frame.place(relx=0.5, rely=0.5, anchor="center",
                        width=result_w)
            tk.Label(frame, text=title, bg=PANEL_2, fg=TEXT,
                     font=ui_font(22, True)).pack(padx=20, pady=(18, 4))
            scores = " · ".join(
                f"{FOUR_NAMES[c]} {self.game.points[c]}"
                for c in self.game.colors
            )
            tk.Label(frame, text=scores, bg=PANEL_2, fg=MUTED,
                     font=ui_font(10), wraplength=max(280, result_w - 40),
                     justify="center").pack(padx=20)
            RoundedButton(
                frame, "НОВАЯ ПАРТИЯ", self.new_game,
                width=220, height=40, bg=PANEL_2, fill=GREEN,
                hover=GREEN_HOVER, fg=GREEN_TEXT,
                font=ui_font(11, True), radius=9,
            ).pack(padx=20, pady=16)
            self._result_frame = frame

    def _dismiss_result(self):
        if self._result_frame is not None:
            try:
                self._result_frame.destroy()
            except tk.TclError:
                pass
            self._result_frame = None

    # ---------- network hooks ----------

    def open_network(self):
        self.app.open_network(mode="4p", four_window=self)

    def start_online(self, session, players, state):
        self.network = session
        self.my_color = session.my_color
        self.online_players = players
        old = (self.game.rows, self.game.cols, tuple(self.game.colors))
        self.game.load_state(state)
        self.player_skins = {color: self.app.skin
                             for color in ("R", "B", "Y", "G", "P")}
        for item in players:
            color = item.get("color")
            if color in self.player_skins:
                skin = self.app.skin_manager.get(item.get("skin"))
                if skin is not None:
                    self.player_skins[color] = skin
        self.selected = None
        self._destinations = set()
        self._dismiss_result()
        new = (self.game.rows, self.game.cols, tuple(self.game.colors))
        if new != old:
            self._rebuild_ui()
        else:
            self.cell = self.board_w / float(self.game.cols)
            self.refresh()

    def update_peer_skin(self, sender, skin_id):
        if not skin_id:
            return
        for item in self.online_players:
            if item.get("pub") == sender and item.get("color") in self.player_skins:
                skin = self.app.skin_manager.get(skin_id)
                if skin is not None:
                    self.player_skins[item["color"]] = skin
                    self.refresh()
                return

    def apply_network_state(self, state, info=None):
        self._animating = False
        self._anim_hide = set()
        try:
            self.canvas.delete("anim_piece")
        except (AttributeError, tk.TclError):
            pass
        old = (self.game.rows, self.game.cols, tuple(self.game.colors))
        self.game.load_state(state)
        new = (self.game.rows, self.game.cols, tuple(self.game.colors))
        self.selected = None
        self._destinations = set()
        self._dismiss_result()
        if new != old:
            self._rebuild_ui()
        else:
            self.cell = self.board_w / float(self.game.cols)
            self.refresh()
        if info:
            self._play_move_sound(info)
        if self.game.game_over:
            self.after(300, self._show_result)

    def close(self):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
            self._resize_after = None
        self._cancel_drag_anim()
        if self.app.network is not None and self.app.network.mode == "4p":
            self.app.close_network()
        self.app.four_window = None
        try:
            self.destroy()
        except tk.TclError:
            pass


# ============================================================
# ENTRY POINT
# ============================================================

def main():
    root = tk.Tk()
    ChessApp(root)
    if os.environ.get("CHESS_UPGRADER_SMOKE"):
        root.attributes("-alpha", 0.0)
        root.after(1200, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
