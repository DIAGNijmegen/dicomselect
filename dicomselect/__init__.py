# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

from dicomselect.__version__ import __version__
from dicomselect.database import Database
from dicomselect.readers.dicom.reader import DICOMImageReader

version = __version__
DatabasePreferMode = Database.PreferMode
ReaderPreferMode = DICOMImageReader.PreferMode

__all__ = [
    "Database",
    "DatabasePreferMode",
    "__version__",
]
