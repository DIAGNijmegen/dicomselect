import sqlite3
from pathlib import Path

import pytest

from dicomselect import Database, DICOMImageReader


def test_input():
    db_path = Path('tests/output/test.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)

    def custom_header_func(reader: DICOMImageReader):
        return {'custom_header': 'text', 'custom_header_int': 23}

    db.create('tests/input/ProstateX', max_workers=1, custom_header_func=custom_header_func)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{db_path} contains no data'
        assert count > 100, f'{db_path} contains an unexpectedly low amount of data'

    # with open(db_path, 'rb') as file1, open('tests/output_expected/test.db', 'rb') as file2:
    #     assert all(a == b for a, b in zip(file1, file2))


def test_input_empty():
    db_path = Path('tests/output/test_empty.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)

    with pytest.raises(sqlite3.DataError):
        db.create('tests/input/ProstateX-empty')


def test_input_flat():
    db_path = Path('tests/output/test_flat.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)

    db.create('tests/input/ProstateX-flat', max_workers=1)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{db_path} contains no data'
        assert count == 7, f'{db_path} contains an unexpected amount of data'


def test_input_duplicates():
    db_path = Path('tests/output/test_duplicates.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)

    db.create('tests/input/ProstateX-duplicates', max_workers=1)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{db_path} contains no data'
        assert count == 7, f'{db_path} contains an unexpected amount of data'