# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import filecmp
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from dicomselect import Database
from dicomselect.convert import LOG_FILENAME
from dicomselect.readers import DICOMImageReader, Reader


@pytest.fixture()
def database(request) -> Database:
    db_path: Path = Path(request.param)
    for path in [db_path, db_path.with_suffix('.pending.db')]:
        if path.exists():
            os.remove(path)
    db_path.parent.mkdir(exist_ok=True)
    return Database(db_path)


@pytest.fixture()
def reader_cls() -> type[DICOMImageReader]:
    class TestDICOMImageReader(DICOMImageReader):
        def __init__(self, file: os.PathLike, is_zip: bool):
            super().__init__(file, is_zip, verify_dicom_filenames=True)

        def _provide_sql_columns(self) -> dict[str, str]:
            return super()._provide_sql_columns() | {'custom_header': 'TEXT', 'custom_header_int': 'INTEGER'}

        def _get_metadata(self) -> dict[str, str]:
            return super()._get_metadata() | {'custom_header': 'text', 'custom_header_int': '23'}

    return TestDICOMImageReader


@pytest.fixture(scope='session')
def plan_execute():
    db_path = Path('tests/output_expected/test.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)
    db.create('tests/input/ProstateX', max_workers=4)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count == 111, f'{db_path} does not contain 111 items!'

    output_path = Path('tests/output')
    if output_path.exists():
        shutil.rmtree(output_path)
    output_path.mkdir()

    output_expected_path = db.path.parent
    shutil.copytree(output_expected_path / 'convert', output_path / 'convert_existing')

    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    plan = db.plan('{patient_id}/prostateX_{series_description}_{instance_creation_time}', query_0000, query_0001)
    plan.target_dir = output_path / 'convert'

    def execute(dirname: str, reader_cls: type[Reader] = DICOMImageReader):
        plan.target_dir = (output_path / dirname).absolute()
        plan_str = plan.to_string()
        with open(output_expected_path / f'{dirname}.to_string.txt', encoding='utf-8', mode='r') as f:
            expected_str = f.read()
            assert len(expected_str[expected_str.find('├──'):]) == len(plan_str[plan_str.find('├──'):]), 'to_string'

        plan.execute(reader_cls=reader_cls, max_workers=1)
        assert filecmp.dircmp(output_expected_path / dirname, output_path / dirname, ignore=[LOG_FILENAME]).diff_files == [], 'dircmp'

        output_log = output_expected_path / dirname / LOG_FILENAME
        assert not output_log.exists() ^ plan.log_path.exists(), 'exists'
        if output_log.exists():
            with open(plan.log_path, encoding='utf-8', mode='r') as test:
                with open(output_expected_path / dirname / LOG_FILENAME, encoding='utf-8', mode='r') as expected:
                    test, expected = test.read().split('\n'), expected.read().split('\n')
                    assert len(test) == len(expected), 'len'
                    for i in range(0, len(test), 2):
                        if 'INFO' in test[i] or i + 1 >= len(test):
                            continue
                        assert test[i + 1] == expected[i + 1], 'i+1'

    return plan, execute

@pytest.fixture()
def reader_cls_pydicom(reader_cls) -> type[DICOMImageReader]:
    class TestDICOMImageReaderPydicom(reader_cls):
        def __init__(self, file: os.PathLike, is_zip: bool):
            super().__init__(file, is_zip)
            # Force prefer_mode to PreferPydicomMetadata (2)
            self._prefer_mode = 2

    return TestDICOMImageReaderPydicom
