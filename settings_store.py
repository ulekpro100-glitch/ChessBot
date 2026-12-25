"""Shared settings and opponents storage for ChessBot."""
import copy
import json
import math
import tempfile
import os
import sys

__version__ = "0.2.0"

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
OPPONENTS_FILE = os.path.join(BASE_DIR, "opponents.json")

DEFAULT_SETTINGS = {
    "vsync": False,
    "fps_limit": 0,
    "bot_draw_score": 20,
    "white_bot_draw_score": 20,
    "white_bot_time": 2.0,
    "adaptive_elo": 650,
    "show_annotations": True,
    "sound_enabled": True,
    "board_theme": "jade",
    "analysis_time": 0.3,
    "flip_board": False,
    "custom_skill": 10,
    "custom_depth": 8,
    "custom_time": 0.5,
    "custom_blunder": 10,
}

# The displayed rating is independent of Stockfish's search limits.
MITTENS = {"elo": 1, "name": "Mittens", "blunder": 0.0, "skill": 20, "depth": 100, "time": 2.0}

DEFAULT_OPPONENTS = [
    {"elo": 100, "name": "Sleepy Kitten", "blunder": 0.80, "skill": 0, "depth": 1, "time": 0.01},
    {"elo": 200, "name": "Curious Puppy", "blunder": 0.70, "skill": 0, "depth": 1, "time": 0.05},
    {"elo": 300, "name": "Fluffy Paw", "blunder": 0.60, "skill": 0, "depth": 1, "time": 0.1},
    {"elo": 400, "name": "Angry Goose", "blunder": 0.50, "skill": 0, "depth": 2, "time": 0.1},
    {"elo": 500, "name": "Street Cat", "blunder": 0.40, "skill": 1, "depth": 2, "time": 0.15},
    {"elo": 600, "name": "Sly Fox", "blunder": 0.30, "skill": 2, "depth": 3, "time": 0.15},
    {"elo": 700, "name": "Wise Owl", "blunder": 0.20, "skill": 3, "depth": 4, "time": 0.2},
    {"elo": 800, "name": "Wolf Pack", "blunder": 0.15, "skill": 4, "depth": 5, "time": 0.2},
    {"elo": 900, "name": "Little Tiger", "blunder": 0.10, "skill": 5, "depth": 5, "time": 0.25},
    {"elo": 1000, "name": "Bear Boss", "blunder": 0.05, "skill": 6, "depth": 6, "time": 0.3},
    MITTENS.copy(),
    {"elo": 500, "name": "Адаптивный (500 ELO)", "blunder": 0.40, "skill": 1, "depth": 2, "time": 0.15, "is_adaptive": True},
]


RANGES = {
    "fps_limit": (0, 999),
    "bot_draw_score": (0, 100), "white_bot_draw_score": (0, 100),
    "white_bot_time": (0.5, 10), "analysis_time": (0.05, 1),
    "adaptive_elo": (100, 1500), "custom_skill": (0, 20),
    "custom_depth": (1, 20), "custom_time": (0.1, 5), "custom_blunder": (0, 60),
}


def _valid_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def normalize(data):
    merged = dict(data)
    for key, default in DEFAULT_SETTINGS.items():
        value = data.get(key)
        if key == "board_theme" and value in ("jade", "oak", "ocean"):
            merged[key] = value
        elif key in RANGES and _valid_number(value):
            lo, hi = RANGES[key]
            merged[key] = type(default)(max(lo, min(hi, value)))
        elif type(default) is bool and type(value) is bool:
            merged[key] = value
        else:
            merged[key] = default
    return merged


def _write_json(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False)
    try:
        with tmp:
            json.dump(data, tmp, indent=4, ensure_ascii=False, allow_nan=False)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def load_settings(path=SETTINGS_FILE):
    try:
        data = _read(path)
        if isinstance(data, dict):
            return normalize(data)
    except (OSError, ValueError):
        pass
    return DEFAULT_SETTINGS.copy()


def save_settings(changes, path=SETTINGS_FILE):
    """Preserve unknown fields and keep an unreadable original intact."""
    current = _read(path)
    if not isinstance(current, dict):
        raise ValueError("Повреждён файл настроек")
    merged = normalize({**current, **changes})
    _write_json(path, merged)
    return merged


def valid_opponent(opp):
    if not isinstance(opp, dict) or not isinstance(opp.get("name"), str):
        return False
    if not opp["name"].strip() or not opp["name"].isprintable() or len(opp["name"]) > 120:
        return False
    if type(opp.get("is_adaptive", False)) is not bool:
        return False
    for key, lo, hi in (("elo", 1, 9999), ("skill", 0, 20), ("depth", 1, 100),
                        ("time", 0.001, 60), ("blunder", 0, 1)):
        value = opp.get(key)
        if not _valid_number(value) or not lo <= value <= hi:
            return False
        if key in ("elo", "skill", "depth") and type(value) is not int:
            return False
    return True


def load_opponents(path=OPPONENTS_FILE):
    try:
        data = _read(path)
        if isinstance(data, list):
            valid = [opp for opp in data if valid_opponent(opp)]
            # Older installers preserve the player's opponents.json. Only
            # upgrade the old built-in entry, leaving custom bots intact.
            for opp in valid:
                if opp["name"] == "Mittens" and opp["elo"] == 9999 and not opp.get("is_adaptive"):
                    opp.update(MITTENS)
            if valid:
                return valid
        if not os.path.exists(path):
            save_opponents(DEFAULT_OPPONENTS, path)
    except (ValueError, OSError):
        pass
    return copy.deepcopy(DEFAULT_OPPONENTS)


def save_opponents(opponents, path=OPPONENTS_FILE):
    _write_json(path, opponents)


def adaptive_stats(elo):
    if elo < 300:
        return {"blunder": 0.8, "skill": 0, "depth": 1, "time": 0.01}
    if elo < 600:
        return {"blunder": 0.6, "skill": 1, "depth": 2, "time": 0.1}
    if elo < 800:
        return {"blunder": 0.4, "skill": 3, "depth": 4, "time": 0.2}
    if elo < 1000:
        return {"blunder": 0.2, "skill": 5, "depth": 5, "time": 0.25}
    return {"blunder": 0.05, "skill": 6, "depth": 6, "time": 0.3}


def custom_opponent(settings):
    return {
        "elo": 0,
        "name": "Свой уровень",
        "blunder": settings.get("custom_blunder", 10) / 100.0,
        "skill": int(settings.get("custom_skill", 10)),
        "depth": int(settings.get("custom_depth", 8)),
        "time": float(settings.get("custom_time", 0.5)),
        "is_custom": True,
    }
