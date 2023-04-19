import sqlite3
from pathlib import Path
from abc import ABC
from typing import Callable, List, Dict, Set
from dataclasses import dataclass

from dicomselect.utils import PathLike


@dataclass
class Row(ABC):
    index: int
    group: Dict[str, str]


class Select:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).resolve()
        conn = sqlite3.connect(self._db_path)
        c = conn.cursor()

        # noinspection SqlDialectInspection,SqlNoDataSourceInspection
        columns = c.execute(f"PRAGMA TABLE_INFO(DATA)").fetchall()
        data = c.execute(f"SELECT * FROM DATA").fetchall()

        row_fields = {result[1]: int if result[2] == 'INTEGER' else str for result in columns}

        self._dynamic_row = dataclass(type('Row', (Row,), {"__annotations__": row_fields | {'group': dict}}))
        self._rows: List[Row] = [self._dynamic_row(**{columns[i][1]: item[i] for i in range(len(columns))} | {'group': dict()}) for
                      item in data]  # too long, wip
        self._included: Set[int] = {r for r in range(len(self._rows))}
        self._columns: List[str] = list(row_fields.keys())

        c.close()

    @property
    def columns(self) -> List[str]:
        return list(self._columns)

    def filter(self, filter_func: Callable[[Row], bool]) -> 'Select':
        # TODO: use inspect to confirm filter_func is of correct signature
        exclude = set()
        for i in self._included:
            if filter_func(self._rows[i]):
                exclude.add(i)
        self._included.difference_update(exclude)
        return self

    def filter_group(self, group_name: str, filter_group_func: Callable[[List[Row]], bool]) -> 'Select':
        # TODO: use inspect to confirm filter_group_func is of correct signature
        groups: Dict[str, List[Row]] = dict()
        for i in self._included:
            group_name = self._rows[i].group[group_name]
            groups[group_name] = groups.get(group_name, []) + [i]
        for group_name, list_row in groups.items():
            if filter_group_func([self._rows[i] for i in list_row]):
                self._included.difference_update(set(list_row))
        return self

    def view(self, *args_wip) -> 'Select':
        # TODO: create a nice print that gives useful info ...
        pass

    def group_by(self, group_name: str, group_func: Callable[[Row], str]) -> 'Select':
        # TODO: use inspect to confirm group_func is of correct signature
        for i in self._included:
            row = self._rows[i]
            group = group_func(row)
            if group:
                row.group[group_name] = group
        return self

    def convert(self, **conversion_options):
        pass
