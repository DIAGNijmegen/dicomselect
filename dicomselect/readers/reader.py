import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Generic, TypeVar


Data = TypeVar('Data')


class Reader(ABC, Generic[Data]):
    def __init__(self, file: os.PathLike, is_zip: bool, **kwargs):
        self._path: Path = Path(file)
        self._is_zip = is_zip

        self._data: Data | None = None
        self._columns: dict[str, str] | None = None
        self._metadata: dict[str, str] | None = None
        self._subpaths: List[Path] | None = None

    def __repr__(self):
        return f'{self.__class__.__name__}({self._path})'

    @property
    def path(self) -> Path:
        return self._path

    @property
    def is_zip(self) -> bool:
        return self._is_zip

    @property
    def columns(self) -> Dict[str, str]:
        if self._columns is None:
            types = ['TEXT', 'INTEGER', 'REAL']
            self._columns = self._provide_sql_columns()
            for k, v in self._columns.items():
                if v not in types:
                    raise ValueError(f'Column `{k}` contains an invalid sqlite datatype: {v}')
        return self._columns

    @property
    def subpaths(self) -> List[Path]:
        if self._subpaths is None:
            self._subpaths = self._get_subpaths()
            for _ in self._subpaths:
                assert isinstance(_, Path), TypeError(f'Expected subpath to be of type Path, but got {type(_).__name__} instead')
        return self._subpaths

    @property
    def metadata(self) -> Dict[str, str]:
        if self._metadata is None:
            self._metadata = self._get_metadata()
            for k, v in self._metadata.items():
                assert isinstance(k, str), TypeError(f'Expected metadata key to be of type str, but got {type(k).__name__} instead')
                assert isinstance(v, str), TypeError(f'Expected metadata value to be of type str, but got {type(v).__name__} instead')
        return self._metadata

    @property
    def data(self) -> Data:
        if self._data is None:
            self._data = self._get_data()
        return self._data

    def clear(self):
        self._columns = None
        self._data = None
        self._metadata = None
        self._subpaths = None

    def convert(self, data: Data) -> dict[str, Data]:
        return {'': data}

    @staticmethod
    @abstractmethod
    def suffixes() -> List[str]:
        pass

    @staticmethod
    @abstractmethod
    def suffixes_zip() -> List[str]:
        pass

    @abstractmethod
    def _provide_sql_columns(self) -> Dict[str, str]:
        pass

    @abstractmethod
    def _get_metadata(self) -> Dict[str, str]:
        pass

    @abstractmethod
    def _get_data(self) -> Data:
        pass

    @abstractmethod
    def _get_subpaths(self) -> List[Path]:
        pass
