import os
from pathlib import Path

import pytest

from dicomselect import Database, Reader
from dicomselect.readers import DICOMImageReader


@pytest.fixture()
def database(request) -> Database:
    db_path: Path = Path(request.param)
    for path in [db_path, db_path.with_suffix('.pending.db')]:
        if path.exists():
            os.remove(path)
    db_path.parent.mkdir(exist_ok=True)
    return Database(db_path)


@pytest.fixture()
def reader_cls() -> type[Reader]:
    class TestDICOMImageReader(DICOMImageReader):
        def __init__(self, file: os.PathLike, is_zip: bool):
            super().__init__(file, is_zip, verify_dicom_filenames=True)

        def _provide_columns(self) -> dict[str, str]:
            return super()._provide_columns() | {'custom_header': 'TEXT', 'custom_header_int': 'INTEGER'}

        def _get_metadata(self) -> dict[str, str]:
            return super()._get_metadata() | {'custom_header': 'text', 'custom_header_int': '23'}

    return TestDICOMImageReader
