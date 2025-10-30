import json
import os
from typing import Set

from .config import BANNED_FILE


def _load_banned() -> Set[int]:
    if os.path.exists(BANNED_FILE):
        try:
            with open(BANNED_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return set(data)
        except Exception:
            return set()
    return set()


BANNED: set[int] = _load_banned()


def save_banned() -> None:
    with open(BANNED_FILE, "w", encoding="utf-8") as f:
        json.dump(list(BANNED), f)
