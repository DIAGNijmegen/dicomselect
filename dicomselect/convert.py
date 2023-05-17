import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from pathlib import Path
from typing import List, Optional, Callable, Dict

import SimpleITK as sitk
from tqdm import tqdm

from dicomselect.reader import DICOMImageReader


class Mutation(Enum):
    OVERWRITE = '~'
    NEW = '+'
    REMOVE = '-'


class Convert:
    def __init__(self, uid: str, path: str, target: str, columns: List[str], values: List[str]):
        if len(columns) != len(values):
            raise RuntimeError()

        self.uid = uid
        self.source = Path(path)
        for col, value in {columns[i]: values[i] for i in range(len(columns))}.items():
            target = target.replace('{' + col + '}', str(value))
        self.target = Path(target)
        self.source_exists = False
        self.target_exists = False

    def __repr__(self):
        return f'{self.source} -> {self.target}'

    def convert(self, suffix: str, source_dir: Path, target_dir: Path, postprocess_func):
        reader = DICOMImageReader(source_dir / self.source)

        image = reader.image
        if postprocess_func:
            image = postprocess_func(image)

        target = (target_dir / self.target).with_suffix(suffix)
        target.parent.mkdir(exist_ok=True)
        target_tmp = target.with_name(f"tmp_{target.name}")
        sitk.WriteImage(image, target_tmp.as_posix(), useCompression=True)
        os.replace(target_tmp, target)

        # for .dicomselect
        return f'{self.uid}\t{target.relative_to(target_dir)}'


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

    def _update(self):
        self.target_dir = self._target_dir  # performs a validation of target dir

        _dicomselect = self.target_dir / '.dicomselect'
        _dicomselect_dict = dict()
        try:
            if _dicomselect.exists():
                with open(_dicomselect, 'r') as dc:
                    for line in dc.readlines():
                        line_expected = re.search(r'([0-9a-f]+)\t(.+)', line)
                        if line_expected:
                            _dicomselect_dict[line_expected.group(1)] = Path(line_expected.group(2))
                        else:
                            raise
        except:
            print('.dicomselect file appears corrupt; overwrite_existing is forcibly set to True')
            self.overwrite_existing = True
            _dicomselect_dict.clear()

        for convert in self._converts:
            convert.source_exists = (self.source_dir / convert.source).exists()
            convert.target_exists = (self.target_dir / convert.target).with_suffix(self.suffix).exists()
            if convert.uid in _dicomselect_dict:
                self._mutation[_dicomselect_dict[convert.uid]] = Mutation.OVERWRITE
            else:
                i = 0
                while True:
                    target = f'{convert.target}_{i}{self.suffix}'
                    if target not in self._mutation:
                        break
                    i += 1
                self._mutation[Path(target)] = Mutation.NEW

        for root, directories, files in os.walk(self.target_dir):
            for fn in files:
                filepath = (Path(root) / fn).relative_to(self.target_dir)
                if filepath not in self._mutation and filepath.name != _dicomselect.name:
                    self._mutation[filepath] = Mutation.REMOVE

    def print(self, save: Optional[Path] = None):
        self._update()
        pass

    def execute(self, max_workers: int = 4, postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        self._update()
        errors = []

        _dicomselect = list()

        # TODO: use self._mutation
        print(f"Converting {len(self._converts)} DICOM series from {self.source_dir} to {self.target_dir}")
        with tqdm(total=len(self._converts)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
            convert_args = (self.suffix, self.source_dir, self.target_dir, postprocess_func)
            futures = [pool.submit(Convert.convert, convert, *convert_args) for convert in self._converts]
            for future in as_completed(futures):
                _dicomselect.append(future.result())
                errors.append(future.exception())
                pbar.update()

        with open(self.target_dir / '.dicomselect', 'w') as f:
            f.write('\n'.join(_dicomselect))

        print(f"Completed conversion with {len(errors)} errors.")
        print(self._format_errors(errors))

    @staticmethod
    def _format_errors(errors):
        return "\t" + "\n\t".join([str(e) for e in errors if e])

