# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import os
from pathlib import Path
from typing import Iterable, List, Union

import SimpleITK as sitk
import numpy as np
import pydicom
import pydicom.errors
import pydicom.multival
import pydicom.tag


class UnreadableDICOMError(BaseException):
    """
    Exception raised when a DICOM series could not be loaded.
    """

    def __init__(self, path: os.PathLike):
        super().__init__(f'Could not read {path} using either SimpleITK or pydicom')


class MissingDICOMFilesError(BaseException):
    """
    Exception raised when a DICOM series has missing DICOM slices.
    """

    def __init__(self, path: os.PathLike):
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


def verify_dicom_filenames(filenames: list[Path]):
    """
    Verify DICOM filenames have increasing numbers, with no gaps

    Common prefixes are removed from the filenames before checking the numbers,
    this allows to verify filenames like "1.2.86.1.dcm", ..., "1.2.86.12.dcm".
    """
    filenames = [os.path.basename(dcm) for dcm in filenames]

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
        return
        # either no numbers in the filenames, or only one file

    missing_slices = False
    for num in range(min(filename_digits), max(filename_digits) + 1):
        if num not in filename_digits:
            missing_slices = True
            break
    if missing_slices:
        raise MissingDICOMFilesError(Path(filenames[-1]).parent)
