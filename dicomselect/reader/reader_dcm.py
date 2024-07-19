import hashlib
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Union

import SimpleITK as sitk
import numpy as np
import pydicom
import pydicom.errors
import pydicom.multival
import pydicom.tag

from dicomselect.dicom import DEFAULT_DICOM_TAGS, DICOMTag, InvalidTagError
from dicomselect.reader.reader import Reader

PathLike = Union[Path, str]


class UnreadableDICOMError(BaseException):
    """
    Exception raised when a DICOM series could not be loaded.
    """

    def __init__(self, path: PathLike):
        super().__init__(f'Could not read {path} using either SimpleITK or pydicom')


class MissingDICOMFilesError(BaseException):
    """
    Exception raised when a DICOM series has missing DICOM slices.
    """

    def __init__(self, path: PathLike):
        super().__init__(f"Missing DICOM slices detected in {path}")


def get_orientation(image_direction: Iterable[float]):
    """sphinx-skip
    Deduce image orientation from DICOM Image Orientation (Patient) Attribute.
    Based on https://gist.github.com/agirault/60a72bdaea4a2126ecd08912137fe641
    and https://stackoverflow.com/questions/70645577/translate-image-orientation-into-axial-sagittal-or-coronal-plane
    and https://stackoverflow.com/questions/69799946/simpleitk-getdirection-explained
    """
    if len(image_direction) != 9:
        return "unknown"

    Ax, Bx, Cx, Ay, By, Cy, Az, Bz, Cz = image_direction
    C = (Cx, Cy, Cz)

    abs_image_z = np.abs(C)
    main_index = list(abs_image_z).index(max(abs_image_z))
    if main_index == 0:
        main_direction = "sagittal"
    elif main_index == 1:
        main_direction = "coronal"
    else:
        main_direction = "transverse"
    return main_direction


def get_pydicom_value(ds: pydicom.dataset.Dataset, key: Union[pydicom.tag.BaseTag, str]) -> str:
    if isinstance(key, str):
        key = '0x' + key.replace('|', '')
    if key in ds:
        result = ds[key]
        if result.is_empty:
            return ''
        result = result.value
        if isinstance(result, (list, pydicom.multival.MultiValue)):
            result = "\\".join([str(v) for v in result])
        return str(result)
    return ''


def get_orientation_matrix(ds: pydicom.FileDataset) -> np.ndarray:
    x, y = np.array(list(map(float, ds.ImageOrientationPatient))).reshape(2, 3)
    return np.stack([x, y, np.cross(x, y)])


def filter_localizer_slices(dicom_slice_paths: List[str]) -> List[str]:
    """sphinx-skip
    Filter out localizer slices (slices with ImageType == LOCALIZER).
    WARNING: this is slow and a heuristic that may not work for all datasets.
    """
    filtered_dicom_slice_paths = []
    for path in dicom_slice_paths:
        reader = sitk.ImageFileReader()
        reader.SetFileName(str(path))
        reader.LoadPrivateTagsOn()
        reader.ReadImageInformation()
        image_type = reader.GetMetaData("0008|0008")
        if "LOCALIZER" not in image_type.upper():
            filtered_dicom_slice_paths.append(path)
    return filtered_dicom_slice_paths


def verify_dicom_filenames(self, filenames: Optional[List[PathLike]] = None) -> bool:
    """
    Verify DICOM filenames have increasing numbers, with no gaps

    Common prefixes are removed from the filenames before checking the numbers,
    this allows to verify filenames like "1.2.86.1.dcm", ..., "1.2.86.12.dcm".
    """
    if filenames is None:
        filenames = [os.path.basename(dcm) for dcm in self._dicom_slice_paths]

    # remove common prefixes
    common_prefix = os.path.commonprefix(filenames)
    if common_prefix:
        filenames = [fn.replace(common_prefix, "") for fn in filenames]
    common_postfix = os.path.commonprefix([fn[::-1] for fn in filenames])[::-1]
    if common_postfix:
        filenames = [fn.replace(common_postfix, "") for fn in filenames]

    # extract numbers from filenames
    filename_digits = [(''.join(c for c in str(fn) if c.isdigit())) for fn in filenames]
    filename_digits = [int(d) for d in filename_digits if d]
    if len(filename_digits) < 2:
        # either no numbers in the filenames, or only one file
        return True

    missing_slices = False
    for num in range(min(filename_digits), max(filename_digits) + 1):
        if num not in filename_digits:
            missing_slices = True
            break
    if missing_slices:
        raise MissingDICOMFilesError(self._path)
    return True


class DICOMImageReader(Reader):
    class PreferMode:
        """
        See :func:`DICOMImageReader.prefer_mode`.
        """
        PreferITKMetadata = 1
        PreferPydicomMetadata = 2
        PreferITKImage = 4
        PreferPydicomImage = 8

    def __init__(self, file: PathLike, prefer_mode: int = None, verify_dicom_filenames: bool = False, allow_raw_tags: bool = True, additional_tags: list[str] = None):
        super().__init__(file)

        self._dcm_tags_str = additional_tags if additional_tags else []
        self._dcm_tags: List[DICOMTag] = []
        self._prefer_mode = prefer_mode if prefer_mode else self.PreferMode.PreferITKImage | self.PreferMode.PreferITKMetadata

        self._allow_raw_tags = allow_raw_tags
        # self._verify_dicom_filenames = verify_dicom_filenames
        # self._is_zip = self._path.suffix == '.zip'
        self._isr = sitk.ImageSeriesReader()
        self._tempdir = tempfile.TemporaryDirectory()

    @property
    def prefer_mode(self) -> int:
        return self._prefer_mode

    def _get_metadata(self) -> Dict[str, str]:
        pref_pydicom = (self.prefer_mode & self.PreferMode.PreferPydicomMetadata) == self.PreferMode.PreferPydicomMetadata
        try:
            with zipfile.ZipFile(self._path) as zf:
                target = zf.extract(member=self._path.relative_to(self.subpaths[self.index]).as_posix(), path=self._tempdir.name)
                metadata = self._read_metadata_from_file(target, pref_pydicom)
        except zipfile.BadZipFile:
            metadata = self._read_metadata_from_file(self.subpaths[self.index], pref_pydicom)

        uid_str = '_'.join([str(metadata[tag.name]) for tag in DEFAULT_DICOM_TAGS])
        metadata['dicomselect_uid'] = hashlib.blake2b(uid_str.encode(), digest_size=32).hexdigest()
        metadata["series_length"] = str(len(self.subpaths))

        return metadata

    def _read_metadata_from_file(self, path: PathLike, pref_pydicom: bool) -> Dict[str, str]:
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
            # collect metadata with DICOM names, e.g. patientsage, as keys)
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
        metadata = {}

        fds = pydicom.Dataset()
        stack = [ds]
        while stack:
            sds = stack.pop()
            for elem in sds:
                if elem.VR == 'SQ':
                    fds.add_new(elem.tag, elem.VR, '')
                    stack.extend(elem.value)
                else:
                    fds.add_new(elem.tag, elem.VR, elem.value)
        ds = fds

        for tag in self._dcm_tags:
            # collect metadata with DICOM names, e.g. patients_age, as keys)
            value = get_pydicom_value(ds, tag.key)
            metadata[tag.name] = tag.convert(value if value is not None else '')
        if self._allow_raw_tags:
            for key in ds.keys():
                # collect all available metadata (with DICOM tags, e.g. 0010|1010, as keys)
                try:
                    tag = DICOMTag('|'.join([str(x).zfill(4) for x in [key.group, key.elem]]))
                    if tag not in self._dcm_tags:
                        value = get_pydicom_value(ds, tag.key)
                        if value is not None:
                            metadata[tag.name] = tag.convert(value)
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

    def _get_data(self):
        pref_pydicom = (self.prefer_mode & self.PreferMode.PreferPydicomMetadata) == self.PreferMode.PreferPydicomMetadata
        try:
            with zipfile.ZipFile(self._path) as zf:
                zf.extractall(path=self._tempdir.name)
                targets = list(Path(self._tempdir.name).iterdir())
        except zipfile.BadZipFile:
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
        reader = sitk.ImageFileReader()
        reader.SetFileName(self.subpaths[self.index].as_posix())
        reader.LoadPrivateTagsOn()
        reader.ReadImageInformation()

        # set metadata
        metadata = {key: reader.GetMetaData(key).strip() for key in reader.GetMetaDataKeys()}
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
        try:
            with zipfile.ZipFile(self._path, 'r') as zf:
                if not (namelist := zf.namelist()):
                    raise RuntimeError('zip file is empty')
                for name in namelist:
                    if any(name.endswith(_) for _ in ['.dcm']):
                        subpaths.append(self._path / name)
            return subpaths
        except zipfile.BadZipFile:
            subpaths = self._isr.GetGDCMSeriesFileNames(self._path.as_posix())
            if len(subpaths) == 0:
                raise MissingDICOMFilesError(self._path)
        return subpaths
