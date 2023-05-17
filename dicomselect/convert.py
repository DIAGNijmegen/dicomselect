from pathlib import Path
from typing import List, Optional, Callable, Dict
import os
from enum import Enum

import SimpleITK as sitk

from dicomselect.reader import DICOMImageReader


class Mutation(Enum):
    EXISTS = '~'
    NEW = '+'
    REMOVE = '-'


class Convert:
    def __init__(self, path: str, target: str, columns: List[str], values: List[str]):
        if len(columns) != len(values):
            raise RuntimeError()

        self.source = path
        self.target = target
        for col, value in {columns[i]: values[i] for i in range(len(columns))}.items():
            self.target = self.target.replace('{' + col + '}', str(value))

    def __repr__(self):
        return self.source + " -> " + self.target

    def convert(self, source_dir: Path, target_dir: Path, postprocess_func):
        reader = DICOMImageReader(source_dir / self.source)

        image = reader.image
        if postprocess_func:
            image = postprocess_func(image)

        target = target_dir / self.target
        target.parent.mkdir(exist_ok=True)
        target_tmp = target.with_name(f"tmp_{target.name}")
        sitk.WriteImage(image, target_tmp.as_posix(), useCompression=True)
        os.replace(target_tmp, target)


class Plan:
    def __init__(self, default_source_dir: Path, converts: List[Convert]):
        self._converts = converts

        # convert_targets = [c.target for c in converts]
        # zfill = max(3, len(str(len(self._converts))))
        # for convert in converts:
        #     i = 0
        #     convert.target = convert.target + '_' + '0' * zfill
        #     while convert.target in convert_targets:
        #         i += 1
        #         convert.target = convert.target[:-(zfill + 1)] + '_' + str(i).zfill(zfill)

        self.source_dir = default_source_dir
        self._target_dir: Path = None
        self._extension: str = '.mha'
        self._remove_existing: bool = True
        self._overwrite_existing: bool = False
        self._mutation: Dict[Convert, str] = dict()

    @property
    def source_dir(self) -> Path:
        return self._source_dir

    @source_dir.setter
    def source_dir(self, value: Path):
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._source_dir = value

    @property
    def target_dir(self) -> Path:
        return self._target_dir

    @target_dir.setter
    def target_dir(self, value: Path):
        assert value is not None, ValueError(f'target_dir is not set.')
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._target_dir = value

    @property
    def extension(self) -> str:
        return self._extension

    @extension.setter
    def extension(self, value: str):
        assert value.startswith('.'), ValueError('extension must start with a period.')
        self._extension = value

    @property
    def remove_existing(self) -> bool:
        return self._remove_existing

    @remove_existing.setter
    def remove_existing(self, value: bool):
        self._remove_existing = value

    @property
    def overwrite_existing(self) -> bool:
        return self._overwrite_existing

    @overwrite_existing.setter
    def overwrite_existing(self, value: bool):
        self._overwrite_existing = value

    def _update(self):
        self.target_dir = self._target_dir  # performs a validation of target dir

        pass

    def print(self):
        pass

    def compare(self):
        pass

    def export(self):
        pass

    def test(self):
        pass

    def execute(self, postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        pass


