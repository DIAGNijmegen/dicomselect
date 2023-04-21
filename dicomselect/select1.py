import sqlite3


class Select:
    def __init__(self, connection: sqlite3.Connection):
        self._cursor = connection
        self._columns = self._cursor.execute('PRAGMA TABLE_INFO(DATA)').fetchall()
        self._columns = tuple([c[1] for c in self._columns if c[2] == 'TEXT'])

    @property
    def view_columns(self):
        return self._columns
