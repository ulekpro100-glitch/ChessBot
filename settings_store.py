"""Shared settings and opponents storage for ChessBot."""
import copy
import json
import os
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
OPPONENTS_FILE = os.path.join(BASE_DIR, "opponents.json")

DEFAULT_SETTINGS = {
    "bot_draw_score": 20,
    "white_bot_draw_score": 20,
    "white_bot_time": 2.0,
    "adaptive_elo": 650,
    "show_annotations": True,
    "sound_enabled": True,
    "analysis_time": 0.3,
    "flip_board": False,
    "custom_skill": 10,
    "custom_depth": 8,
    "custom_time": 0.5,
    "custom_blunder": 10,
}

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
    {"elo": 9999, "name": "Mittens", "blunder": 0.00, "skill": 20, "depth": 20, "time": 2.0},
    {"elo": 500, "name": "Адаптивный (500 ELO)", "blunder": 0.40, "skill": 1, "depth": 2, "time": 0.15, "is_adaptive": True},
]


def _write_json(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp, path)


def load_settings(path=SETTINGS_FILE):
    data = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    for key, value in data.items():
        merged[key] = value
    return merged


def save_settings(changes, path=SETTINGS_FILE):
    """Merge changes into the current file, preserving unknown keys."""
    merged = load_settings(path)
    if isinstance(changes, dict):
        merged.update(changes)
    _write_json(path, merged)
    return merged


def load_opponents(path=OPPONENTS_FILE):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                valid = []
                for opp in data:
                    if not isinstance(opp, dict):
                        continue
                    if not {"elo", "name", "blunder", "skill", "depth", "time"} <= set(opp):
                        continue
                    valid.append(opp)
                if valid:
                    return valid
        except Exception:
            pass
    opponents = copy.deepcopy(DEFAULT_OPPONENTS)
    try:
        save_opponents(opponents, path)
    except Exception:
        pass
    return opponents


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
