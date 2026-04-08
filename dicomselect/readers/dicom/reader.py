# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import os
import hashlib
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Union

import SimpleITK as sitk
import numpy as np
import pydicom
import pydicom.errors
import pydicom.multival
import pydicom.tag

from .tags import DEFAULT_DICOM_TAGS, DICOMTag, InvalidTagError
from .utils import UnreadableDICOMError, MissingDICOMFilesError, get_pydicom_value, filter_localizer_slices, get_orientation, get_orientation_matrix, verify_dicom_filenames
from ..reader import Reader


class DICOMImageReader(Reader[sitk.Image]):
    """
    Reads a folder of DICOM slices (or a zip archive containing them) into a SimpleITK image.

    By default, metadata and image data are read using SimpleITK. SimpleITK does not support
    DICOM tags nested inside sequences — to collect nested tags, set ``PreferPydicomMetadata``
    in ``prefer_mode``. See :class:`PreferMode` for all options.

    Args:
        file:
            Path to the folder containing the DICOM slices, or to a zip archive containing them.
        is_zip:
            Whether ``file`` is a zip archive.
        prefer_mode:
            Combination of :class:`PreferMode` flags controlling whether SimpleITK or pydicom
            is used for metadata and image reading. Defaults to
            ``PreferITKImage | PreferITKMetadata``.
        verify_dicom_filenames:
            Verify that DICOM filenames contain increasing numbers with no gaps.
        allow_raw_tags:
            Collect all DICOM tags present in the file, in addition to the default set.
            When using pydicom, nested sequence tags are expanded automatically.
        additional_tags:
            Extra DICOM tags to collect, specified as ``'GGGG|EEEE'`` strings
            (e.g. ``['0054|0016']``). A full list of available tags can be found in
            :mod:`dicomselect.readers.dicom.constants`.

    Examples:

        Basic usage::

            reader = DICOMImageReader('path/to/dicom/folder', is_zip=False)
            image = reader.data
            metadata = reader.metadata

        Custom subclass with pydicom and nested tag support::

            class MyReader(DICOMImageReader):
                def __init__(self, file, is_zip=False):
                    super().__init__(
                        file, is_zip=is_zip,
                        allow_raw_tags=True,
                        prefer_mode=(
                            DICOMImageReader.PreferMode.PreferPydicomImage
                            | DICOMImageReader.PreferMode.PreferPydicomMetadata
                        ),
                    )
    """
    class PreferMode:
        """
        See :func:`DICOMImageReader.prefer_mode`.
        """
        PreferITKMetadata = 1
        PreferPydicomMetadata = 2
        PreferITKImage = 4
        PreferPydicomImage = 8

    def __init__(self, file: os.PathLike, is_zip: bool, prefer_mode: int = None, verify_dicom_filenames: bool = False, allow_raw_tags: bool = True, additional_tags: list[str] = None):
        super().__init__(file, is_zip)

        self._dcm_tags_str = additional_tags if additional_tags else []
        self._dcm_tags: List[DICOMTag] = []
        self._prefer_mode = prefer_mode if prefer_mode else self.PreferMode.PreferITKImage | self.PreferMode.PreferITKMetadata
        self._verify_dicom_filenames = verify_dicom_filenames
        self._index = 0

        self._allow_raw_tags = allow_raw_tags
        self._isr = sitk.ImageSeriesReader()
        self._tempdir = tempfile.TemporaryDirectory()

    @staticmethod
    def suffixes() -> List[str]:
        """Returns ``['.dcm']``."""
        return ['.dcm']

    @staticmethod
    def suffixes_zip() -> List[str]:
        """Returns ``['.zip']``."""
        return ['.zip']

    @property
    def prefer_mode(self) -> int:
        return self._prefer_mode

    @property
    def index(self) -> int:
        return self._index

    @index.setter
    def index(self, value: int):
        self._index = value
        if self._subpaths is not None:
            assert self.subpaths[value], ValueError(f'subpaths[{value}] does not exist')

    def _provide_sql_columns(self) -> Dict[str, str]:
        columns = {tag.name: tag.column_type for tag in self._dcm_tags} | {'series_length': 'INTEGER'}
        for key in self.metadata.keys():
            if key not in columns:
                columns[key] = 'TEXT'
        return columns

    def _get_metadata(self) -> Dict[str, str]:
        self._dcm_tags = DEFAULT_DICOM_TAGS + [DICOMTag(tag) for tag in self._dcm_tags_str]

        pref_pydicom = (self.prefer_mode & self.PreferMode.PreferPydicomMetadata) == self.PreferMode.PreferPydicomMetadata
        if self.is_zip:
            with zipfile.ZipFile(self._path) as zf:
                target = zf.extract(member=self.subpaths[self.index].relative_to(self._path).as_posix(), path=self._tempdir.name)
                metadata = self._read_metadata_from_file(target, pref_pydicom)
        else:
            metadata = self._read_metadata_from_file(self.subpaths[self.index], pref_pydicom)

        uid_str = '_'.join([str(metadata[tag.name]) for tag in DEFAULT_DICOM_TAGS])
        metadata['dicomselect_uid'] = hashlib.blake2b(uid_str.encode(), digest_size=32).hexdigest()
        metadata['series_length'] = str(len(self.subpaths))

        return metadata

    def _read_metadata_from_file(self, path: os.PathLike, pref_pydicom: bool) -> Dict[str, str]:
        for _ in [0, 1] if pref_pydicom else [1, 0]:
            try:
                if _ == 0:
                    with pydicom.dcmread(path, stop_before_pixels=True) as ds:
                        return self._collect_metadata_pydicom(ds)
                if _ == 1:
                    reader = sitk.ImageFileReader()
                    reader.SetFileName(str(path))
                    reader.LoadPrivateTagsOn()
                    reader.ReadImageInformation()
                    return self._collect_metadata_sitk(reader)
            except:
                continue
        raise UnreadableDICOMError(path)

    def _collect_metadata_sitk(self, ref: Union[sitk.Image, sitk.ImageFileReader]) -> Dict[str, str]:
        metadata = {}
        for tag in self._dcm_tags:
            # collect metadata with DICOM names, e.g. patients_age, as keys)
            metadata[tag.name] = tag.convert(ref.GetMetaData(tag.key.lower()).strip() if ref.HasMetaDataKey(tag.key) else '')
        if self._allow_raw_tags:
            for key in ref.GetMetaDataKeys():
                # collect all available metadata (with DICOM tags, e.g. 0010|1010, as keys)
                try:
                    tag = DICOMTag(key)
                    if tag not in self._dcm_tags:
                        metadata[tag.name] = tag.convert(ref.GetMetaData(tag.key).strip())
                except InvalidTagError:
                    continue

        for tag, func in [
            ('image_spacing_in_plane', lambda: str(ref.GetSpacing()[0:2])),
            ('image_direction', lambda: get_orientation(ref.GetDirection())),
            ('image_origin', lambda: str(ref.GetOrigin())),
        ]:
            try:
                metadata[tag] = func()
            except BaseException as e:
                metadata[tag] = str(e.__class__)

        return metadata

    def _collect_metadata_pydicom(self, ds: "pydicom.dataset.Dataset") -> Dict[str, str]:
        def _collect_recurse(dataset, prefix=""):
            collected = {}
            for elem in dataset:
                if elem.VR == 'SQ':
                    for i, item in enumerate(elem):
                        # Always use the Tag ID for consistency, we resolve to name later
                        seq_tag = f"{elem.tag.group:04x}|{elem.tag.elem:04x}".upper()
                        new_prefix = f"{prefix}{seq_tag}__{i}__"
                        collected.update(_collect_recurse(item, prefix=new_prefix))
                else:
                    key = f"{elem.tag.group:04x}|{elem.tag.elem:04x}".upper()
                    full_key = f"{prefix}{key}"
                    
                    val = elem.value
                    if isinstance(val, (list, pydicom.multival.MultiValue)):
                        val = "\\".join([str(v) for v in val])
                    
                    collected[full_key] = str(val) if val is not None else ''
            return collected

        metadata = {}
        collected = _collect_recurse(ds)

        for tag in self._dcm_tags:
            # collect metadata with DICOM names, e.g. patients_age, as keys)
            value = collected.get(tag.key.upper())
            metadata[tag.name] = tag.convert(value if value is not None else '')

        if self._allow_raw_tags:
            for key, val in collected.items():
                parts = key.split('__')
                
                try:
                    translated_parts = []
                    for part in parts:
                        if '|' in part:
                            part_tag = DICOMTag(part)
                            translated_parts.append(part_tag.name)
                        else:
                            translated_parts.append(part)
                    
                    full_name = "__".join(translated_parts)
                    raw_tag_str = parts[-1]
                    root_tag_obj = DICOMTag(raw_tag_str)
                    
                    if len(parts) > 1:
                        metadata[full_name] = root_tag_obj.convert(val)
                    elif root_tag_obj not in self._dcm_tags:
                        metadata[full_name] = root_tag_obj.convert(val)
                            
                except InvalidTagError:
                    continue

        for tag, func in [
            ('spacing_in_plane', lambda: str(ds.PixelSpacing[0:2])),
            ('image_direction', lambda: get_orientation([]))
        ]:
            try:
                metadata[tag] = func()
            except BaseException as e:
                metadata[tag] = str(e.__class__)

        return metadata

    def _get_data(self) -> sitk.Image:
        pref_pydicom = (self.prefer_mode & self.PreferMode.PreferPydicomMetadata) == self.PreferMode.PreferPydicomMetadata
        if self.is_zip:
            with zipfile.ZipFile(self._path) as zf:
                zf.extractall(path=self._tempdir.name)
                targets = list(Path(self._tempdir.name).iterdir())
        else:
            targets = self.subpaths

        primary_reader = self._read_image_pydicom if pref_pydicom else self._read_image_sitk
        fallback_reader = self._read_image_sitk if pref_pydicom else self._read_image_pydicom

        try:
            return primary_reader(targets)
        except RuntimeError:
            return fallback_reader(targets)

    def _read_image_sitk(self, paths: list[Path]) -> sitk.Image:
        """
        Read image using SimpleITK.

        Args:
            path
                path to the folder containing the DICOM slices. The folder should contain the DICOM slices,
                or a zip file containing the DICOM slices. (default = self.path)

        Returns:
            image
        """

        paths = [_.as_posix() for _ in paths]
        self._isr.SetFileNames(paths)
        try:
            data: sitk.Image = self._isr.Execute()
        except RuntimeError:
            # try again while removing localizer slices
            self._dicom_slice_paths = filter_localizer_slices(paths)
            data: sitk.Image = self._isr.Execute()

        # read metadata from the last DICOM slice
        ifr = sitk.ImageFileReader()
        ifr.SetFileName(self.subpaths[self.index].as_posix())
        ifr.LoadPrivateTagsOn()
        ifr.ReadImageInformation()

        # set metadata
        metadata = {key: ifr.GetMetaData(key).strip() for key in ifr.GetMetaDataKeys()}
        for key, value in metadata.items():
            if len(value) > 0:
                value = value.encode("utf-8", "ignore").decode("utf-8")
                data.SetMetaData(key, value)

        return data

    def _read_image_pydicom(self, paths: list[Path]) -> sitk.Image:
        """
        Read image using pydicom. Warning: experimental! This function has limited capabilities.

        Parameters
        ----------
        path: PathLike
            path to the folder containing the DICOM slices. The folder should contain the DICOM slices,
            or a zip file containing the DICOM slices.
            default: self.path

        Returns
        -------
        image: SimpleITK.Image
        """
        files = [pydicom.dcmread(_) for _ in paths]

        # skip files with no SliceLocation (eg. scout views)
        slices = filter(lambda a: hasattr(a, 'SliceLocation'), files)
        slices = sorted(slices, key=lambda s: s.SliceLocation)

        # create and fill 3D array
        data: np.ndarray = np.zeros([len(slices)] + list(slices[0].pixel_array.shape))
        for index, s in enumerate(slices):
            data[index, :, :] = s.pixel_array

        # convert to SimpleITK
        data: sitk.Image = sitk.GetImageFromArray(data)
        ref = slices[self.index]  # corresponds to the same slice as with SimpleITK
        data.SetSpacing(list(ref.PixelSpacing) + [ref.SliceThickness])
        data.SetOrigin(ref.ImagePositionPatient)
        data.SetDirection(tuple(get_orientation_matrix(ref).transpose().flatten()))

        for key in ref.keys():
            # collect all available metadata (with DICOM tags, e.g. 0010|1010, as keys)
            value = get_pydicom_value(ref, key)
            if value is not None:
                value = value.encode("utf-8", "ignore").decode("utf-8")
                key = str(key).replace(", ", "|").replace("(", "").replace(")", "")
                data.SetMetaData(key, value)

        return data

    def _get_subpaths(self, file: Path = None) -> List[Path]:
        subpaths = []
        if self.is_zip:
            with zipfile.ZipFile(self._path, 'r') as zf:
                if not (namelist := zf.namelist()):
                    raise RuntimeError('zip file is empty')
                for name in namelist:
                    if any(name.endswith(_) for _ in ['.dcm']):
                        subpaths.append(self._path / name)
            return subpaths
        else:
            subpaths = [Path(_) for _ in self._isr.GetGDCMSeriesFileNames(self._path.as_posix())]
            if len(subpaths) == 0:
                raise MissingDICOMFilesError(self._path)

        if self._verify_dicom_filenames:
            verify_dicom_filenames(subpaths)

        return subpaths
