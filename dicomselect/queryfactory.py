import sqlite3
from typing import Tuple, Optional


class QueryFactory:
    def __init__(self, connection: sqlite3.Connection):
        self._conn = connection
        self._cursor = connection.cursor()
        column_info = self.execute('PRAGMA TABLE_INFO(data)').fetchall()
        self.columns: Tuple[str] = tuple([c[1] for c in column_info if c[1] != 'id'])
        self.views = dict()
        self.total = -1

    def execute(self, sql: str) -> sqlite3.Cursor:
        return self._cursor.execute(sql)

    def create(self, view: Optional[str]):
        from dicomselect.query import Query
        return Query(self, view)

    def clear_views(self):
        for v in self.execute('SELECT name FROM sqlite_master WHERE type="view"').fetchall():
            view_name: str = v[0]
            if view_name.startswith(__package__):
                self.execute(f'DROP VIEW {view_name}')