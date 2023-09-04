import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple, Union

import SimpleITK as sitk
from tqdm import tqdm
from treelib import Tree

from dicomselect.reader import DICOMImageReader


LOG_FILENAME = 'dicomselect_convert.log'
CustomPostprocessFunction = Callable[[DICOMImageReader], Union[sitk.Image, Dict[str, sitk.Image]]]


class Convert:
    def __init__(self, uid: str, source: str, target: str, columns: List[str], values: List[str]):
        if len(columns) != len(values):
            raise RuntimeError()

        self.uid = uid
        self.source = Path(source)
        for col, value in zip(columns, values):
            target = self._column_replace_sanitize(target, col, value)
        self.target = Path(target)

    # noinspection RegExpRedundantEscape
    @staticmethod
    def _column_replace_sanitize(text: str, col: str, value):
        placeholder = '{' + col + '}'
        value = str(value)
        # no non-printable characters
        value = re.sub(r'[\x00-\x1F]', '☒', value)
        # forbidden ascii characters
        value = re.sub(r'[<>:"\/\\\|\?\*]', '#', value)
        # may not end with a dot or space
        value = re.sub(r'[\. ]+$', '', value)
        # if the result is empty, return [col]=blank instead
        if len(value) == 0:
            return f'{col}=blank'
        return text.replace(placeholder, value)

    def __repr__(self):
        return f'{self.source} -> {self.target}'

    def convert(self, extension: str, source_dir: Path, target_dir: Path,
                postprocess_func: Optional[CustomPostprocessFunction] = None) -> str:
        reader = DICOMImageReader(source_dir / self.source)

        if postprocess_func:
            # apply postprocess function
            return_value = postprocess_func(reader)
            msg = f'PostProcessFunction did not return an Image or a Dict[str, Image] ({str(self)})'

            if return_value is None or not return_value:
                return
            elif isinstance(return_value, sitk.Image):
                convert_dict: Dict[str, sitk.Image] = {'': return_value}
            elif isinstance(return_value, dict):
                for key, image in return_value.items():
                    assert isinstance(key, str), ValueError(msg)
                    assert isinstance(image, sitk.Image), ValueError(msg)
                convert_dict: Dict[str, sitk.Image] = return_value
            else:
                raise ValueError(msg)
        else:
            convert_dict: Dict[str, sitk.Image] = {'': reader.image}

        # write images to disk
        for suffix, image in convert_dict.items():
            name = str(self.target) + suffix + extension
            target = target_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target_tmp = target.parent / ('tmp_' + target.name)
            sitk.WriteImage(image, target_tmp.as_posix(), useCompression=True)
            os.replace(target_tmp, target)


class Plan:
    def __init__(self, default_source_dir: Path, converts: List[Convert]):
        self._converts = converts

        self._remove_existing: bool = False
        self._overwrite_existing: bool = False
        self._source_dir = default_source_dir
        self._extension = '.mha'
        self._target_dir: Path = None

        self._missing: List[Path] = []
        self._invalidated = True

    def _invalidate(self, attr: str, value):
        if getattr(self, attr) != value:
            self._invalidated = True

    @property
    def source_dir(self) -> Path:
        """
        Source directory, containing your data that is to be converted.
        """
        return self._source_dir

    @source_dir.setter
    def source_dir(self, value: os.PathLike):
        value = Path(value).absolute()
        assert value.exists() and value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        self._invalidate('source_dir', value)
        self._source_dir = value

    @property
    def target_dir(self) -> Path:
        """
        Target directory, to contain the converted data.
        """
        return self._target_dir

    @target_dir.setter
    def target_dir(self, value: os.PathLike):
        assert value is not None, ValueError('target_dir is not set.')
        value = Path(value).absolute()
        assert not value.exists() or value.is_dir(), NotADirectoryError(f'{value} is not a directory.')
        if value.exists():
            files = list(value.iterdir())
            assert len(files) == 0 or files == [LOG_FILENAME], ValueError(f'{value} is not empty.')
        self._invalidate('target_dir', value)
        self._target_dir = value

    @property
    def extension(self) -> str:
        """
        The extension defines the converted filetype. See https://simpleitk.readthedocs.io/en/master/IO.html#images
        for possible file formats to convert to.
        """
        return self._extension

    @extension.setter
    def extension(self, value: str):
        assert value.startswith('.'), ValueError('extension must start with a period.')
        self._invalidate('extension', value)
        self._extension = value

    def _validate(self):
        if not self._invalidated:
            return

        self.source_dir = self._source_dir  # performs a validation of source dir
        self.target_dir = self._target_dir  # performs a validation of target dir

        sources: Dict[str, List[Convert]] = dict()
        targets: Dict[str, List[Convert]] = dict()
        missing: List[Convert] = []
        for convert in tqdm(self._converts, desc=f"Preparing conversion plan"):
            source, target = convert.source.as_posix(), convert.target.as_posix()
            sources[source] = sources.get(source, []) + [convert]
            targets[target] = targets.get(target, []) + [convert]
            if not (self.source_dir / convert.source).exists():
                missing.append(convert)

        errors = []
        for d, txt in [(sources, 'sources'), (targets, 'targets')]:
            for key, converts in d.items():
                if len(converts) > 1:
                    errors.append(f'Error: Duplicate {txt} found:\n\t' + '\n\t'.join([str(c) for c in converts]))
        for convert in missing:
            errors.append(f'Error: Missing source file for {str(convert)}')

        if len(errors) > 0:
            raise ValueError('\n'.join(errors))

        self._invalidated = False

    def _tree(self) -> Tree:
        self._validate()

        tree = Tree()
        root = tree.create_node('.', Path('.'))
        for convert in self._converts:
            prev_parent = root
            path = Path(convert.target)
            for parent in path.parents:
                if parent not in tree:
                    tree.create_node(str(parent), parent, parent=prev_parent.identifier)
            tree.create_node(path.with_suffix(self.extension), path, parent=path.parent)

        return tree

    def to_string(self) -> str:
        """
        The conversion plan as a string, in a tree representation.

        Returns
        -------
        The representation.
        """
        self._validate()

        tree = self._tree()
        text = 'dicomselect conversion plan\n'
        for param in ['source_dir', 'target_dir', 'extension']:
            text += '\n' + f'{param:<20}{getattr(self, param)}'
        return text + '\n\n' + tree.show(stdout=False)

    def execute(self, max_workers: int = 1, postprocess_func: Optional[CustomPostprocessFunction] = None):
        """
        Execute the conversion plan.

        Parameters
        ----------
        max_workers: int
            Max workers for the parallel process.
        postprocess_func:
            Postprocess function, providing a DICOMImageReader. If it returns False, the conversion is skipped. If it
            returns a SimpleITK.Image, the conversion is executed using the returned image. If it returns a dict of
            [str, SimpleITK.Image], it converts each entry, where key is attached to the end of the name template.
            Note that multiple converted files from one image will not be cached and will be marked for deletion in future
            plans due to the anonymous nature of this function.
        """
        self._validate()
        errors = []

        try:
            convert_args = (self.extension, self.source_dir, self.target_dir, postprocess_func)

            if not self.target_dir.exists():
                self.target_dir.mkdir(parents=True)

            def _execute(convert: Convert) -> Optional[str]:
                return convert.convert(*convert_args)

            print(f"Converting {len(self._converts)} DICOM series from {self.source_dir} to {self.target_dir}")
            with tqdm(total=len(self._converts), desc=f"Converting to {self.extension}") as pbar:
                if max_workers > 1:
                    with ThreadPoolExecutor(max_workers=max_workers) as pool:
                        futures = [pool.submit(_execute, convert) for convert in self._converts]
                        for future in as_completed(futures):
                            errors.append(future.exception())
                            pbar.update()
                else:
                    for convert in self._converts:
                        try:
                            _execute(convert)
                        except Exception as e:
                            errors.append(e)
                        pbar.update()
        finally:
            errors = [e for e in errors if e]
            error = f"Completed conversion with {len(errors)} errors.\n" + self._format_errors(errors)
            print(error)
            with open(self.target_dir / LOG_FILENAME, 'w') as f:
                f.write(error)

    @staticmethod
    def _format_errors(errors):
        return "\t" + "\n\t".join([str(e) for e in errors if e])

    def __str__(self) -> str:
        return self.to_string()
