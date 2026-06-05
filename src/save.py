import json
import os
from datetime import datetime

SAVE_DIR = os.path.join(os.path.expanduser("~"), ".sudoku_grillme")
SAVE_FILE = os.path.join(SAVE_DIR, "save.json")

_DIFF_STAT = {
    "best_time": None,
    "total_time": 0,
    "games_won": 0,
    "games_played": 0,
    "clean_wins": 0,
}

DEFAULT_SETTINGS = {
    "theme": "bright",
    "language": "zh",
    "music_vol": 0.5,
    "sfx_vol": 0.8,
    "muted": False,
    "fullscreen": False,
}


def _default() -> dict:
    return {
        "settings": DEFAULT_SETTINGS.copy(),
        "stats": {
            "easy": _DIFF_STAT.copy(),
            "medium": _DIFF_STAT.copy(),
            "hard": _DIFF_STAT.copy(),
            "expert": _DIFF_STAT.copy(),
            "daily": _DIFF_STAT.copy(),
        },
        "current_game": None,
        "daily": {},
    }


def load() -> dict:
    os.makedirs(SAVE_DIR, exist_ok=True)
    if not os.path.exists(SAVE_FILE):
        return _default()
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        default = _default()
        for key, val in default.items():
            if key not in data:
                data[key] = val
        for k, v in default["settings"].items():
            data["settings"].setdefault(k, v)
        for diff, stat in default["stats"].items():
            data["stats"].setdefault(diff, stat.copy())
            for sk, sv in stat.items():
                data["stats"][diff].setdefault(sk, sv)
        return data
    except Exception:
        return _default()


def save(data: dict):
    os.makedirs(SAVE_DIR, exist_ok=True)
    with open(SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def record_completion(data: dict, difficulty: str, elapsed: float, used_hints: bool):
    stats = data["stats"][difficulty]
    stats["games_played"] += 1
    stats["games_won"] += 1
    stats["total_time"] += int(elapsed)
    if stats["best_time"] is None or elapsed < stats["best_time"]:
        stats["best_time"] = int(elapsed)
    if not used_hints:
        stats["clean_wins"] += 1


def format_time(seconds) -> str:
    if seconds is None:
        return "--:--"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def avg_time(stats: dict) -> str:
    won = stats.get("games_won", 0)
    if won == 0:
        return "--:--"
    return format_time(stats.get("total_time", 0) / won)


def win_rate(stats: dict) -> str:
    played = stats.get("games_played", 0)
    if played == 0:
        return "0%"
    return f"{stats.get('games_won', 0) * 100 // played}%"
