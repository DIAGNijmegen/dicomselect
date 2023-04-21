import sqlite3


class Select:
    def __init__(self, connection: sqlite3.Connection):
        self._cursor = connection