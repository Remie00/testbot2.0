import aiosqlite
from typing import Any, Dict, List, Optional, Tuple


class Database:
    def __init__(self, path: str) -> None:
        self._path = path
        self._conn: Optional[aiosqlite.Connection] = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not connected")
        return self._conn

    async def connect(self) -> None:
        if self._conn is None:
            self._conn = await aiosqlite.connect(self._path)
            self._conn.row_factory = aiosqlite.Row

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def init(self) -> None:
        await self.conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                caption TEXT,
                media_type TEXT,
                file_id TEXT,
                is_order INTEGER NOT NULL DEFAULT 0,
                is_published INTEGER NOT NULL DEFAULT 0,
                channel_message_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS order_takes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL,
                freelancer_id INTEGER NOT NULL,
                taken_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(entry_id, freelancer_id)
            );

            CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                caption TEXT,
                media_type TEXT,
                file_id TEXT,
                is_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        await self.conn.commit()

    # Drafts
    async def add_draft(
        self,
        author_id: int,
        caption: str,
        media: Optional[Tuple[str, str]],
        is_order: bool,
    ) -> int:
        media_type: Optional[str] = None
        file_id: Optional[str] = None
        if media:
            media_type, file_id = media
        cur = await self.conn.execute(
            "INSERT INTO drafts (author_id, caption, media_type, file_id, is_order) VALUES (?, ?, ?, ?, ?)",
            (author_id, caption, media_type, file_id, int(is_order)),
        )
        await self.conn.commit()
        return int(cur.lastrowid)

    async def count_drafts(self) -> int:
        async with self.conn.execute("SELECT COUNT(*) AS c FROM drafts") as cur:
            row = await cur.fetchone()
            return int(row["c"]) if row else 0

    async def get_draft_by_index(self, index: int) -> Optional[Dict[str, Any]]:
        async with self.conn.execute(
            "SELECT * FROM drafts ORDER BY created_at ASC, id ASC LIMIT 1 OFFSET ?",
            (index,),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def update_draft(
        self,
        draft_id: int,
        *,
        caption: Optional[str] = None,
        media: Optional[Tuple[str, str]] = None,
    ) -> None:
        sets: List[str] = []
        params: List[Any] = []
        if caption is not None:
            sets.append("caption = ?")
            params.append(caption)
        if media is not None:
            sets.append("media_type = ?")
            sets.append("file_id = ?")
            params.extend([media[0], media[1]])
        if not sets:
            return
        params.append(draft_id)
        await self.conn.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE id = ?", params)
        await self.conn.commit()

    async def pop_draft_by_index(self, index: int) -> Optional[Dict[str, Any]]:
        # Fetch draft
        draft = await self.get_draft_by_index(index)
        if not draft:
            return None
        await self.conn.execute("DELETE FROM drafts WHERE id = ?", (draft["id"],))
        await self.conn.commit()
        return draft

    # Entries
    async def create_entry(
        self,
        author_id: int,
        caption: str,
        media: Optional[Tuple[str, str]],
        is_order: bool,
    ) -> int:
        media_type: Optional[str] = None
        file_id: Optional[str] = None
        if media:
            media_type, file_id = media
        cur = await self.conn.execute(
            """
            INSERT INTO entries (author_id, caption, media_type, file_id, is_order, is_published)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (author_id, caption, media_type, file_id, int(is_order)),
        )
        await self.conn.commit()
        return int(cur.lastrowid)

    async def set_entry_channel_message_id(self, entry_id: int, message_id: Optional[int]) -> None:
        await self.conn.execute(
            "UPDATE entries SET channel_message_id = ? WHERE id = ?",
            (message_id, entry_id),
        )
        await self.conn.commit()

    async def list_user_publications(self, author_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        async with self.conn.execute(
            """
            SELECT id, caption, channel_message_id
            FROM entries
            WHERE author_id = ? AND is_published = 1
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (author_id, limit),
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def count_user_publications(self, author_id: int) -> int:
        async with self.conn.execute(
            "SELECT COUNT(*) AS c FROM entries WHERE author_id = ? AND is_published = 1",
            (author_id,),
        ) as cur:
            row = await cur.fetchone()
            return int(row["c"]) if row else 0

    # Orders
    async def take_order(self, entry_id: int, freelancer_id: int) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO order_takes (entry_id, freelancer_id) VALUES (?, ?)",
            (entry_id, freelancer_id),
        )
        await self.conn.commit()

    async def list_taken_orders(self, freelancer_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        async with self.conn.execute(
            """
            SELECT e.caption, e.channel_message_id
            FROM order_takes ot
            JOIN entries e ON e.id = ot.entry_id
            WHERE ot.freelancer_id = ?
            ORDER BY ot.taken_at DESC
            LIMIT ?
            """,
            (freelancer_id, limit),
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    async def count_taken_orders(self, freelancer_id: int) -> int:
        async with self.conn.execute(
            "SELECT COUNT(*) AS c FROM order_takes WHERE freelancer_id = ?",
            (freelancer_id,),
        ) as cur:
            row = await cur.fetchone()
            return int(row["c"]) if row else 0

