import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import SimpleITK as sitk
from tqdm import tqdm
from treelib import Tree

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
            target = self._column_replace_sanitize(target, col, value)
        self.target = Path(target)
        self.source_exists = False
        self.target_exists = False

    # noinspection RegExpRedundantEscape
    @staticmethod
    def _column_replace_sanitize(text: str, col: str, value):
        placeholder = '{' + col + '}'
        text = text.replace(placeholder, str(value))
        # no non-printable characters
        text = re.sub(r'[\x00-\x1F]', '', text)
        # forbidden ascii characters
        text = re.sub(r'[<>:"\/\\\|\?\*]', '_', text)
        # may not end with a dot or space
        text = re.sub(r'[\. ]+$', '', text)
        # if the result is empty, return [col]=blank instead
        if len(text) == 0:
            return f'{col}=blank'
        return text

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

        self.remove_existing: bool = False
        self.overwrite_existing: bool = False
        self.source_dir = default_source_dir
        self.suffix = '.mha'
        self._target_dir: Path = None

        self._mutation: Dict[Path, Tuple[Mutation, Convert]] = dict()

    @property
    def source_dir(self) -> Path:
        return self._source_dir

    @source_dir.setter
    def source_dir(self, value: os.PathLike):
        value = Path(value)
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._source_dir = value.absolute()

    @property
    def target_dir(self) -> Path:
        return self._target_dir

    @target_dir.setter
    def target_dir(self, value: os.PathLike):
        value = Path(value)
        assert value is not None, ValueError('target_dir is not set.')
        assert value.exists(), NotADirectoryError(f'{value} does not exist.')
        assert value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._target_dir = value.absolute()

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

    def _update_mutations(self):
        self.target_dir = self._target_dir  # performs a validation of target dir

        _dicomselect = self.target_dir / '.dicomselect'
        _dicomselect_dict = dict()
        try:
            if _dicomselect.exists():
                with open(_dicomselect, 'r') as fp:
                    for line in fp.readlines():
                        line_expected = re.search(r'([0-9a-f]+)\t(.+)', line)
                        if line_expected:
                            _dicomselect_dict[line_expected.group(1)] = Path(line_expected.group(2))
                        else:
                            raise
        except:
            print('.dicomselect file appears corrupt; overwrite_existing is forcibly set to True')
            self.overwrite_existing = True
            _dicomselect_dict.clear()

        self._mutation.clear()
        for convert in tqdm(self._converts, desc=f"Preparing conversion plan..."):
            convert.source_exists = (self.source_dir / convert.source).exists()
            convert.target_exists = (self.target_dir / convert.target).with_suffix(self.suffix).exists()
            if convert.uid in _dicomselect_dict:
                self._mutation[_dicomselect_dict[convert.uid]] = (Mutation.OVERWRITE, convert)
            else:
                i = 0
                while True:
                    target = f'{convert.target}_{i}{self.suffix}'
                    if target not in self._mutation:
                        break
                    i += 1
                self._mutation[Path(target)] = (Mutation.NEW, convert)

        if self.remove_existing:
            # gather a list of files in target_dir that are not in the conversion plan
            for root, directories, files in tqdm(os.walk(self.target_dir), desc=f"Checking existing files in {self.target_dir}..."):
                for fn in files:
                    filepath = (Path(root) / fn).relative_to(self.target_dir)
                    if filepath not in self._mutation and filepath.name != _dicomselect.name:
                        self._mutation[filepath] = (Mutation.REMOVE, None)

        mutation_list = list(self._mutation.items())
        for path, (mut, _) in mutation_list:
            del_overwrite = not self.overwrite_existing and mut == Mutation.OVERWRITE
            del_remove = not self.remove_existing and mut == Mutation.REMOVE
            if del_overwrite or del_remove:
                self._mutation.pop(path)

    def compile(self) -> "Plan":
        """
        Compiles the conversion plan given the current parameters.

        Returns
        -------
        self
        """
        self._update_mutations()
        return self

    def __str__(self) -> str:
        """
        Convert the conversion plan to a string, as tree representation.

        Returns
        -------
        The conversion plan as a string.
        """
        tree = Tree()
        root = tree.create_node('.', Path('.'))
        for path, (mut, _) in self._mutation.items():
            prev_parent = root
            for parent in path.parents:
                if parent not in tree:
                    tree.create_node(str(parent), parent, parent=prev_parent.identifier)
            tree.create_node(f'({mut.value}) {path.name}', path, parent=path.parent)

        text = 'dicomselect conversion plan\n\n'
        parameters = ['source_dir', 'target_dir', 'suffix', 'overwrite_existing', 'remove_existing']
        for p in parameters:
            p_attr = getattr(self, p)
            if isinstance(p_attr, Path):
                p_attr = p_attr.as_posix()
            text += f'{p:<20}{p_attr}\n'

        text += '\n' + tree.show(stdout=False)

        return text

    def save(self, path: os.PathLike) -> str:
        """Save the conversion plan to a file."""
        path = Path(path)
        if path.is_dir():
            path = path / 'dicomselect_conversion_plan.json'

        conversion_plan = ...  # TODO: implement
        with open(path, 'w') as f:
            f.write(conversion_plan)

    @staticmethod
    def from_file(path: os.PathLike) -> "Plan":
        """Load a conversion plan from a file."""
        path = Path(path)
        if path.is_dir():
            path = path / 'dicomselect_conversion_plan.json'

        with open(path, 'r') as f:
            raise NotImplementedError

    def execute(self, max_workers: int = 4, postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        """
        Execute the conversion plan.

        Parameters
        ----------
        max_workers: int
            Max workers for the parallel process.
        postprocess_func:
            Postprocess function which takes a SimpleITK.Image and expects an output SimpleITK.Image, just prior to conversion.
        """
        self._update_mutations()
        errors = []
        _dicomselect = []
        convert_args = (self.suffix, self.source_dir, self.target_dir, postprocess_func)

        def _execute(path: Path, convert: Convert):
            if convert:
                convert.convert(*convert_args)
            else:
                os.remove(self.target_dir / path)

        print(f"Converting {len(self._converts)} DICOM series from {self.source_dir} to {self.target_dir}")
        with tqdm(total=len(self._converts)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(_execute, path, convert) for path, (_, convert) in self._mutation.items()]
            for future in as_completed(futures):
                _dicomselect.append(future.result())
                errors.append(future.exception())
                pbar.update()

        with open(self.target_dir / '.dicomselect', 'w') as f:
            f.write('\n'.join([item for item in _dicomselect if item]))

        print(f"Completed conversion with {len(errors)} errors.")
        print(self._format_errors(errors))

    @staticmethod
    def _format_errors(errors):
        return "\t" + "\n\t".join([str(e) for e in errors if e])
