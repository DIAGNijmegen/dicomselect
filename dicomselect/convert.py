import re
from pathlib import Path
from typing import List, Optional, Callable, Dict, Union, Set, Tuple
import os
from enum import Enum

import SimpleITK as sitk

from dicomselect.reader import DICOMImageReader


class Mutation(Enum):
    OVERWRITE = '~'
    NEW = '+'
    REMOVE = '-'


class Convert:
    def __init__(self, id: str, path: str, target: str, columns: List[str], values: List[str]):
        if len(columns) != len(values):
            raise RuntimeError()

        self.source = Path(path)
        for col, value in {columns[i]: values[i] for i in range(len(columns))}.items():
            target = target.replace('{' + col + '}', str(value))
        self.target = Path(f'{target}_{id}')
        self.source_exists = False
        self.target_exists = False

    def __repr__(self):
        return f'{self.source} -> {self.target}'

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

        self.remove_existing: bool = True
        self.overwrite_existing: bool = False
        self.source_dir = default_source_dir
        self.suffix = '.mha'

        self._target_dir: Path = None
        self._mutation: Dict[Path, int] = dict()

    @property
    def source_dir(self) -> Path:
        return self._source_dir

    @source_dir.setter
    def source_dir(self, value: os.PathLike):
        value = Path(value)
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._source_dir = value

    @property
    def target_dir(self) -> Path:
        return self._target_dir

    @target_dir.setter
    def target_dir(self, value: os.PathLike):
        value = Path(value)
        assert value is not None, ValueError(f'target_dir is not set.')
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._target_dir = value

    @property
    def suffix(self) -> str:
        return self._suffix

    @suffix.setter
    def suffix(self, value: str):
        assert value.startswith('.'), ValueError('extension must start with a period.')
        self._suffix = value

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

    def _add_mutation(self, key: Path, value: Mutation):
        i = 0

        while key in self._mutation:
            pass

    def _update(self):
        self.target_dir = self._target_dir  # performs a validation of target dir
        path_int: Dict[Path, int] = dict()

        stem_suffix = self.suffix.replace('.', r'\.')
        stem_regex = rf'__\d+{stem_suffix}$'

        for root, directories, files in os.walk(self.target_dir):
            for fn in files:
                filepath = (Path(root) / fn).relative_to(self.target_dir)
                stem = re.search(stem_regex, filepath.name)
                if stem:
                    filepath = filepath.parent / filepath.name[:stem.span()[0]]
                path_int[filepath] = path_int.get(filepath, 0) + 1

        for convert in self._converts:
            convert.source_exists = (self.source_dir / convert.source).exists()
            convert.target_exists = (self.target_dir / convert.target).exists()
            path_int[convert.target] = path_int.get(convert.target, 0) + 1

        # source and target are always unique, so i can do a pure add/remove/overwrite now


        pass

    def print(self, save: Optional[Path] = None):
        self._update()
        pass

    def test(self):
        pass

    def execute(self, postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        pass


