import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Generic, TypeVar


Data = TypeVar('Data')


class Reader(ABC, Generic[Data]):
    def __init__(self, file: os.PathLike, is_zip: bool, **kwargs):
        self._path: Path = Path(file)
        self._is_zip = is_zip
        self._data = None
        self._index = 0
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

    @staticmethod
    @abstractmethod
    def suffixes() -> List[str]:
        pass

    @staticmethod
    @abstractmethod
    def suffixes_zip() -> List[str]:
        pass

    @property
    def columns(self) -> Dict[str, str]:
        types = ['TEXT', 'INTEGER', 'REAL']
        columns = self._provide_columns()
        for k, v in columns.items():
            if v not in types:
                raise ValueError(f'Column `{k}` contains an invalid sqlite datatype: {v}')
        return columns

    @abstractmethod
    def _provide_columns(self) -> Dict[str, str]:
        pass

    @property
    def index(self) -> int:
        return self._index

    @index.setter
    def index(self, value: int):
        self._index = value if self._subpaths is None else min(value, len(self._subpaths))

    @property
    def metadata(self) -> Dict[str, str]:
        if self._metadata is None:
            self._metadata = self._get_metadata()
        return self._metadata

    @metadata.setter
    def metadata(self, value: Dict[str, str]):
        assert isinstance(value, dict), TypeError(f"Expected a dictionary, got {type(value).__name__}")
        for key, val in value.items():
            assert isinstance(key, str), TypeError(f"Expected key to be str, got {type(key).__name__}")
            assert isinstance(val, str), TypeError(f"Expected value to be str, got {type(val).__name__}")
        self._metadata = value
        self.columns  # check if value is valid wrt column info

    @abstractmethod
    def _get_metadata(self) -> Dict[str, str]:
        pass

    @property
    def data(self) -> Data:
        if self._data is None:
            self._data = self._get_data()
        return self._data

    @data.setter
    def data(self, value: Data):
        self._data = value

    @abstractmethod
    def _get_data(self) -> Data:
        pass

    def convert(self, data: Data) -> dict[str, Data]:
        return {'': data}

    @property
    def subpaths(self) -> List[Path]:
        if self._subpaths is None:
            self._subpaths = self._get_subpaths()
        self.index = self._index
        return self._subpaths

    @abstractmethod
    def _get_subpaths(self) -> List[Path]:
        pass

    def clear(self):
        self._data = None
        self._metadata = None
        self._subpaths = None
