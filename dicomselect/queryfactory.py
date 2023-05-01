import sqlite3
from typing import Tuple, Optional


class QueryFactory:
    def __init__(self, cursor: sqlite3.Cursor):
        self.cursor = cursor
        column_info = self.cursor.execute('PRAGMA TABLE_INFO(data)').fetchall()
        self.columns: Tuple[str] = tuple([c[1] for c in column_info if c[2] == 'TEXT'])
        self.views = dict()
        self.total = -1

    def create(self, view: Optional[str]):
        from dicomselect.query import Query
        return Query(self, view)

    def clear_views(self):
        for v in self.cursor.execute('SELECT name FROM sqlite_master WHERE type="view"').fetchall():
            view_name: str = v[0]
            if view_name.startswith(__package__):
                self.cursor.execute(f'DROP VIEW {view_name}')