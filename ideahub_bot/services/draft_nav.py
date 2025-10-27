from typing import Dict


class DraftNavigator:
    def __init__(self) -> None:
        self._index: Dict[int, int] = {}

    def get(self, user_id: int) -> int:
        return self._index.get(user_id, 0)

    def set(self, user_id: int, index: int) -> None:
        self._index[user_id] = index

    def next(self, user_id: int, count: int) -> int:
        if count <= 0:
            self._index[user_id] = 0
            return 0
        idx = (self.get(user_id) + 1) % count
        self._index[user_id] = idx
        return idx

    def prev(self, user_id: int, count: int) -> int:
        if count <= 0:
            self._index[user_id] = 0
            return 0
        idx = (self.get(user_id) - 1) % count
        self._index[user_id] = idx
        return idx

