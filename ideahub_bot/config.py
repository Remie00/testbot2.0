import os
from typing import Optional


def _load_env_if_needed() -> None:
    """Load environment variables from .env without overriding existing ones.

    - Tries python-dotenv if available.
    - Falls back to a minimal built-in parser that walks up from CWD.
    - Also attempts to load a package-local .env alongside this file.
    """

    def _safe_set(key: str, value: str) -> None:
        if key and key not in os.environ:
            os.environ[key] = value

    try:
        from dotenv import load_dotenv, find_dotenv  # type: ignore

        root_env: Optional[str] = None
        try:
            root_env = find_dotenv(filename=".env", usecwd=True)  # type: ignore[arg-type]
        except TypeError:
            root_env = find_dotenv()

        if root_env:
            load_dotenv(root_env, override=False)

        pkg_env = os.path.join(os.path.dirname(__file__), ".env")
        if os.path.exists(pkg_env):
            load_dotenv(pkg_env, override=False)

        return
    except Exception:
        pass

    def _find_env_upwards(start_dir: str) -> Optional[str]:
        curr = os.path.abspath(start_dir)
        while True:
            candidate = os.path.join(curr, ".env")
            if os.path.isfile(candidate):
                return candidate
            parent = os.path.dirname(curr)
            if parent == curr:
                return None
            curr = parent

    root_env = _find_env_upwards(os.getcwd())
    if root_env and os.path.isfile(root_env):
        try:
            with open(root_env, "r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    _safe_set(key, val)
        except Exception:
            pass

    pkg_env = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.isfile(pkg_env):
        try:
            with open(pkg_env, "r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    _safe_set(key, val)
        except Exception:
            pass


_load_env_if_needed()

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "changeme")
ADMINS_FILE = os.getenv("ADMINS_FILE", "admins.json")
DB_PATH = os.getenv("DB_PATH", "ideahub.db")
BANNED_FILE = os.getenv("BANNED_FILE", "banned.json")


def require_bot_token() -> str:
    """Return BOT_TOKEN or raise a clear error if missing."""
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise ValueError("❌ BOT_TOKEN is missing. Set BOT_TOKEN in .env or environment variables.")
    return token

