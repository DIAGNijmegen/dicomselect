import sqlite3
from typing import Iterable, Optional, Tuple, List, Dict

from rapidfuzz import process


class QueryFactory:
    def __init__(self, cursor: sqlite3.Cursor):
        self.cursor = cursor
        column_info = self.cursor.execute('PRAGMA TABLE_INFO(data)').fetchall()
        self.columns: Tuple[str] = tuple([c[1] for c in column_info if c[2] == 'TEXT'])
        self.views = dict()
        self.total = -1

    def create(self, view: Optional['Query'] = None) -> 'Query':
        return Query(self, view)

    def clear_views(self):
        for v in self.cursor.execute('SELECT name FROM sqlite_master WHERE type="view"').fetchall():
            view_name: str = v[0]
            if view_name.startswith(__package__):
                self.cursor.execute(f'DROP VIEW {view_name}')
                

class Query:
    def __init__(self, factory: QueryFactory, view: str):
        self._factory = factory
        self._view = view

    @property
    def count(self) -> int:
        if self._view:
            return self._factory.views[self._view]
        if self._factory.total == -1:
            self._factory.total = self._factory.cursor.execute('SELECT COUNT(*) FROM data').fetchone()[0]
        return self._factory.total

    @property
    def columns(self):
        """
        Return a tuple containing the names of all the columns in the database.

        Returns
        -------
        Tuple
            A tuple of column names.
        """
        return self._factory.columns

    def info(self):
        """
        TODO
        """
        if self._view:
            rows: List[tuple] = self._factory.cursor.execute(f'SELECT DISTINCT * FROM data WHERE id IN (SELECT id FROM {self._view})').fetchall()
            cols: Dict[Dict[str, int]] = dict()
            for i, c in enumerate(self.columns, 1):
                cols[c] = {}
                for r in rows:
                    value = r[i]
                    cols[c][value] = cols[c].get(value, 0) + 1
            sorted_by_dissimilarity = sorted(sorted(cols.keys()), key=lambda k: len(cols[k]), reverse=True)
            for key in sorted_by_dissimilarity:
                print(key)
                items = sorted(cols[key].items(), key=lambda a: a[1], reverse=True)
                for value, count in items:
                    count: str = f'({count})'.ljust(len(str(len(rows))) + 2)
                    print(f'\t{count} {value}')
        else:
            raise MemoryError('unfiltered info() operation is not recommended, use a database browser instead')
        return self

    def distinct_values(self, column: str) -> List[str]:
        """
        Retrieve distinct values from a specified column.

        Parameters
        ----------
        column : str
            The name of the column to retrieve distinct values from.
        """
        if self._view:
            distinct: List[Tuple[str]] = self._factory.cursor.execute(f'SELECT DISTINCT {column} FROM data WHERE id IN (SELECT id FROM {self._view})').fetchall()
        else:
            distinct: List[Tuple[str]] = self._factory.cursor.execute(f'SELECT DISTINCT ({column}) FROM data').fetchall()
        return [d[0] for d in distinct]

    def where_raw(self, sql: str) -> 'Query':
        """
        Create a query based on a raw SQL query.

        Parameters
        ----------
        sql : str
            SQL query. "... WHERE" is prefixed.

        Raises
        ------
        ValueError
            Invalid SQL.
        """
        new_view = self._create_new_view('WHERE ' + sql)
        return self._factory.create(new_view)

    def where(self, column: str, operator: str, *values: str, groupby_any: str = None, groupby_all: str = None):
        """
        Filter the dataset based on the given column, operator, and values. The result can be combined with other queries
        using the union(), difference(), and intersect() methods.

        Parameters
        ----------
        name : str
            Query identifier. Used to operate with union(), difference(), and intersect() methods.
        column : str
            Name of the column to query. The name is case-sensitive. The columns property can be used to obtain a list
            of all available columns.
        operator : str
            Valid operators include '=', '<>', '!=', '>', '>=', '<', '<=', 'like', 'regexp', 'between', and 'in'.
        *values : str
            Values to query. Providing more values than expected will create OR chains, eg. (column='a') OR (column='b')
        groupby_any : str, optional
            If provided, the rows are grouped by the given column before the query is executed. The query is performed on
            each group, and if any in a group passes the query, those groups are returned.
        groupby_all : str, optional
            If provided, the rows are grouped by the given column before the query is executed. The query is performed on
            each group, and if all in a group passes the query, those groups are returned.
        """
        loc = locals()
        self._check_if_exists('column', self.columns, loc['column'], loc['groupby_any'], loc['groupby_all'])

        values = [f'"{v}"' for v in values]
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

        condition = f'{column} {operator} ({values})'
        if groupby_any and groupby_all:
            raise ValueError(f'only group_by_any or group_by_all may be defined, not both')
        if groupby_any:
            sql_where = f'WHERE {condition} GROUP BY {groupby_any} HAVING COUNT(*) > 0'
        elif groupby_all:
            sql_where = f'WHERE {condition} GROUP BY {groupby_all} HAVING COUNT(*) = SUM(CASE WHEN {condition} THEN 1 ELSE 0 END)'
        else:
            sql_where = f'WHERE {condition}'

        new_view = self._create_new_view(sql_where)
        return self._factory.create(new_view)

    def intersect(self, where: Optional['Query']) -> 'Query':
        """
        Create a new view by intersecting the results of the specified queries.

        Parameters
        ----------
        where : Query
            The query to intersect. Leave empty to intersect using the last two queries.

        Raises
        ------
        ValueError
            If any of the specified queries do not exist.
        """
        new_view = self._create_new_view_set_operation(where, 'INTERSECT')
        return self._factory.create(new_view)

    def union(self, where: Optional['Query']):
        """
        Create a new query by taking the union of the results of the specified queries.

        Parameters
        ----------
        where : Query
            The query to union. Leave empty to union using the last two queries.

        Raises
        ------
        ValueError
            If any of the specified queries do not exist.
        """
        new_view = self._create_new_view_set_operation(where, 'UNION')
        return self._factory.create(new_view)

    def difference(self, where: Optional['Query']):
        """
        Create a new query by taking the difference of the results of the specified queries.

        Parameters
        ----------
        where : Query
            The query to subtract. Leave empty to subtract using the last two queries.

        Raises
        ------
        ValueError
            If any of the specified queries do not exist.
        """
        new_view = self._create_new_view_set_operation(where, 'EXCEPT')
        return self._factory.create(new_view)

    def as_sql(self) -> str:
        """
        TODO
        """

    def _create_new_view(self, sql: str) -> str:
        new_view = __package__ + str(len(self._factory.views))
        if self._view:
            self._factory.cursor.execute(
                f'CREATE VIEW {new_view} AS SELECT id FROM {self._view} WHERE id IN (SELECT id FROM DATA {sql});')
        else:
            self._factory.cursor.execute(f'CREATE VIEW {new_view} AS SELECT id FROM data {sql};')

        self._factory.views[new_view] = self._factory.cursor.execute(f'SELECT COUNT(id) FROM {new_view};').fetchone()[0]
        self._factory.views = dict(sorted(self._factory.views.items(), key=lambda x: x[1]))
        return new_view

    def _create_new_view_set_operation(self, where: 'Query', operation: str):
        self._check_if_exists('query', self._factory.views.keys(), where._view)
        views = [key for key in self._factory.views.keys() if key == self._view or key == where._view]
        # CREATE VIEW my_union_view AS SELECT id FROM view1 {operation} SELECT id FROM view2;
        return self._create_new_view(f'IN {views[0]} {operation} {views[1]}')

    @staticmethod
    def _check_if_exists(item_type: str, possible_items: Iterable, *items):
        for item in items:
            if item is not None and item not in possible_items:
                suggest = process.extractOne(item, possible_items, score_cutoff=25)
                suggest = f', did you mean {suggest[0]}?' if suggest else ''
                raise ValueError(f'{item_type} "{item}" does not exist{suggest}')
