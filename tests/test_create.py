import sqlite3
from pathlib import Path

import pytest

from dicomselect.database import Database


def test_input_dir():
    db_path = Path('./output/test.db')
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)
    db.create('./input/ProstateX', max_workers=4)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{db_path} contains no data'
        assert count > 100, f'{db_path} contains an unexpectedly low amount of data'


def test_input_dir_empty():
    db_path = './output/test.db'
    db = Database(db_path)

    with pytest.raises(sqlite3.DataError):
        db.create('./input/ProstateX-empty')
