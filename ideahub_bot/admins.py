import json
import os
from typing import Set

from .config import ADMINS_FILE


def _load_admins() -> Set[int]:
    if os.path.exists(ADMINS_FILE):
        try:
            with open(ADMINS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return set(data)
        except Exception:
            return set()
    return set()


ADMINS: set[int] = _load_admins()


def save_admins() -> None:
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(ADMINS), f)

