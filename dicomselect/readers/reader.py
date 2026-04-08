# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Generic, TypeVar


Data = TypeVar('Data')


class Reader(ABC, Generic[Data]):
    """
    Abstract base class for file readers used during database creation and conversion.

    A Reader is responsible for reading a single file or directory and providing its metadata
    (for database creation) and data (for conversion). Subclass this to support custom file formats,
    or subclass :class:`~dicomselect.readers.dicom.reader.DICOMImageReader` to customise DICOM reading behaviour.

    Args:
        file: Path to the file or directory to read.
        is_zip: Whether the file is a zip archive.
    """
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
        """Release cached metadata, data, columns, and subpaths."""
        self._columns = None
        self._data = None
        self._metadata = None
        self._subpaths = None

    def convert(self, data: Data) -> dict[str, Data]:
        """
        Convert loaded data into one or more output files.

        Returns a dict mapping filename suffix to data. The default implementation returns
        ``{'': data}``, producing a single output file with no extra suffix. Override this
        to split or skip output — return an empty dict to skip conversion entirely, or
        multiple entries to produce multiple output files per series.

        Args:
            data: The data returned by :attr:`data`.

        Returns:
            A dict mapping filename suffix (str) to output data.
        """
        return {'': data}

    @staticmethod
    @abstractmethod
    def suffixes() -> List[str]:
        """File suffixes this reader handles (e.g. ``['.dcm']``)."""
        pass

    @staticmethod
    @abstractmethod
    def suffixes_zip() -> List[str]:
        """Zip file suffixes this reader handles (e.g. ``['.zip']``)."""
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
