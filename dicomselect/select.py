import sqlite3
from abc import ABC
from dataclasses import dataclass
from os import PathLike
from pathlib import Path
from typing import Callable, Dict, List, Set


@dataclass
class Row(ABC):
    """Row is a dataclass that represents a row in the database. It is dynamically created based on the columns in the database."""
    index: int
    group: Dict[str, str]


class DatabaseSelecter:
    def __init__(self, db_path: PathLike):
        """
        DatabaseSelecter is a class that allows for easy filtering and grouping of a database with info from DICOM scans.
        """
        self._db_path = Path(db_path).resolve()
        conn = sqlite3.connect(self._db_path)
        c = conn.cursor()

        # noinspection SqlDialectInspection,SqlNoDataSourceInspection
        column_info = c.execute(f"PRAGMA TABLE_INFO(DATA)").fetchall()
        data = c.execute(f"SELECT * FROM DATA").fetchall()

        row_fields = {result[1]: int if result[2] == 'INTEGER' else str for result in column_info}

        self._dynamic_row = dataclass(type('Row', (Row,), {"__annotations__": row_fields | {'group': dict}}))
        self._rows: List[Row] = [self._dynamic_row(**{column_info[i][1]: item[i] for i in range(len(column_info))} | {'group': dict()}) for
                      item in data]  # too long, wip
        self._included: Set[int] = {r for r in range(len(self._rows))}
        self._columns: List[str] = list(row_fields.keys())

        c.close()

    @property
    def columns(self) -> List[str]:
        """Returns a list of the column names in the database."""
        return list(self._columns)

    def filter(self, filter_func: Callable[[Row], bool]) -> 'DatabaseSelecter':
        """Filters the database based on the filter_func. filter_func should take a Row and return a bool."""
        # TODO: use inspect to confirm filter_func is of correct signature
        self._included = {i for i in self._included if not filter_func(self._rows[i])}
        return self

    def filter_group(self, group_name: str, filter_group_func: Callable[[List[Row]], bool]) -> 'DatabaseSelecter':
        # TODO: use inspect to confirm filter_group_func is of correct signature
        groups: Dict[str, List[Row]] = dict()
        for i in self._included:
            group_name = self._rows[i].group[group_name]
            groups[group_name] = groups.get(group_name, []) + [i]
        for group_name, list_row in groups.items():
            if filter_group_func([self._rows[i] for i in list_row]):
                self._included.difference_update(set(list_row))
        return self

    def view(self, *args_wip) -> 'DatabaseSelecter':
        # TODO: create a nice print that gives useful info ...
        pass

    def group_by(self, group_name: str, group_func: Callable[[Row], str]) -> 'DatabaseSelecter':
        # TODO: use inspect to confirm group_func is of correct signature
        for i in self._included:
            row = self._rows[i]
            group = group_func(row)
            if group:
                row.group[group_name] = group
        return self

    def convert(self, **conversion_options):
        pass
