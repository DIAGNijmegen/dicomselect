import sqlite3
from typing import List


class Select:
    def __init__(self, connection: sqlite3.Connection):
        self._cursor = connection
        self._columns = self._cursor.execute('PRAGMA TABLE_INFO(DATA)').fetchall()
        self._columns = tuple([c[1] for c in self._columns if c[2] == 'TEXT'])
        self._views = []

    @property
    def view_columns(self):
        return self._columns

    def view_distinct(self, column: str):
        self._cursor.execute(f'SELECT DISTINCT ({column}) FROM DATA').fetchall()

    def where_raw(self, name: str, sql: str):
        self._sql_to_view(name, sql)

    def where(self, name: str, column: str, operator: str, *values: str, groupby_any: str = None, groupby_all: str = None):
        """

        :param name:
            Query identifier. Used to operate with union, difference and intersect.
        :param column:
            Column to query.
        :param operator:
            Valid operators are '=', '<>', '!=', '>', '>=', '<', '<=', 'like', 'regexp', 'between', 'in'.
        :param values:
            Values to query.
        :param groupby_any:
            Normally, the query is performed per row in column. Prior to the query, rows can be grouped by column.
        :param groupby_all:

        """
        valid_operators = '=', '<>', '!=', '>', '>=', '<', '<=', 'like', 'regexp', 'between', 'in'
        if operator in valid_operators[:9]:
            value_error = ValueError(f'expected 1 value, got {len(values)}: {values}')
            assert len(values) == 1, value_error
            values = values[0]
        elif operator in valid_operators[9:10]:  # between
            value_error = ValueError(f'expected 2 values, got {len(values)}: {values}')
            assert len(values) == 2, value_error
            values = f'{values[0]} AND {values[1]}'
        elif operator in valid_operators[10:]:  # in
            value_error = ValueError(f'expected values, got {len(values)}')
            assert len(values) > 0, value_error
            values = '(' + ', '.join(values) + ')'
        else:
            raise ValueError(f'{operator} is an invalid operator, valid operators are {valid_operators}')

        condition = f'{column} {operator} {values}'
        sql = f'SELECT * FROM data WHERE {condition}'

        if groupby_any and groupby_all:
            raise ValueError(f'only group_by_any or group_by_all may be defined, not both')
        if groupby_any:
            sql += f' GROUP BY {groupby_any} HAVING COUNT(*) > 0'
        elif groupby_all:
            sql = f'SELECT * FROM data GROUP BY {groupby_all} HAVING COUNT(*) = SUM(CASE WHEN {condition} THEN 1 ELSE 0 END)'

        self._sql_to_view(name, sql)

    def _sql_to_view(self, name: str, sql: str):
        self._cursor.execute(f'CREATE VIEW {name} AS {sql} WITH CACHED')
        count = self._cursor.execute('SELECT COUNT(id) FROM {name}').fetchall()[0]

    def _sort_views(self, wheres: List[str]):

        pass

    def intersect(self, name: str, *wheres: str):
        pass # SELECT * FROM data IN view1 INTERSECT view2 INTERSECT

    def union(self, name: str, *wheres: str):
        pass

    def difference(self, name: str, *where: str):
        pass
