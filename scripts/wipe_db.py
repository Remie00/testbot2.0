import os
import sqlite3
import shutil
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "ideahub.db")
BACKUP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "backups")


def main():
    if not os.path.exists(DB_PATH):
        print(f"DB not found: {DB_PATH}")
        return

    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"ideahub-{ts}.db.bak")
    shutil.copy2(DB_PATH, backup_path)
    print(f"Backup created: {backup_path}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    try:
        # Count rows before delete (for feedback)
        cur.execute("SELECT COUNT(*) FROM order_takes")
        ot_before = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM entries")
        e_before = cur.fetchone()[0]

        cur.execute("DELETE FROM order_takes")
        cur.execute("DELETE FROM entries")
        # reset autoincrement sequences
        try:
            cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('entries','order_takes')")
        except Exception:
            pass
        conn.commit()

        print(f"Deleted rows — order_takes: {ot_before}, entries: {e_before}")
    except Exception as ex:
        conn.rollback()
        raise
    finally:
        conn.close()

    # Optional vacuum to reclaim space
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("VACUUM")
        conn.close()
        print("VACUUM done")
    except Exception:
        pass

    print("Wipe completed successfully")


if __name__ == "__main__":
    main()

