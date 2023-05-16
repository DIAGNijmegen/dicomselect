from pathlib import Path
from typing import List, Optional, Callable
import os

import SimpleITK as sitk

from dicomselect.reader import DICOMImageReader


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

        self._source_dir = default_source_dir
        self._target_dir: Path = None
        self._extension: str = '.mha'
        self._remove_existing: bool = True
        self._overwrite_existing: bool = False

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
        assert not value.exists() or value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._source_dir = value

    # def configure(self, source_dir: Optional[Path] = None, target_dir: Optional[Path] = None, extension: Optional[str] = None, ):

    def print(self, source_dir: Path, target_dir: Path):
        pass

    def compare(self):
        pass

    def export(self):
        pass

    def test(self):
        pass

    def execute(self, postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        pass


