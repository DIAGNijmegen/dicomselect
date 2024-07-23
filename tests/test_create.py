import os
import sqlite3

import pytest


@pytest.mark.parametrize('database', ['tests/output/test.db'], indirect=True)
def test_input(database, reader_cls):
    database.create('tests/input/ProstateX', max_workers=2, reader_cls=reader_cls)

    with sqlite3.connect(database.path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{database.path} contains no data ({count} > 0)'
        assert count == 111


@pytest.mark.parametrize('database', ['tests/output/test_existing.db'], indirect=True)
def test_input_existing(database, reader_cls):
    database.create('tests/input/ProstateX', max_workers=2, reader_cls=reader_cls)

    to_delete = 30
    count = lambda: conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]

    with sqlite3.connect(database.path) as conn:
        count_before = count()
        assert count_before == 111
        conn.execute(f'DELETE FROM data WHERE ROWID IN (SELECT ROWID FROM data ORDER BY ROWID LIMIT {to_delete})')
        count_after = count()
        assert count_after == count_before - to_delete

    database.create('tests/input/ProstateX', max_workers=2, reader_cls=TestDICOMImageReader, update=True)

    with sqlite3.connect(database.path) as conn:
        count_after = count()
        assert count_after == count_before


@pytest.mark.parametrize('database', ['tests/output/test_empty.db'], indirect=True)
def test_input_empty(database):
    with pytest.raises(sqlite3.DataError):
        database.create('tests/input/ProstateX-empty')


@pytest.mark.parametrize('database', ['tests/output/test_flat.db'], indirect=True)
def test_input_flat(database, reader_cls):
    database.create('tests/input/ProstateX-flat', max_workers=1, reader_cls=reader_cls)

    with sqlite3.connect(database.path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{database.path} contains no data ({count} > 0)'
        assert count == 9, f'{database.path} contains an unexpected amount of data ({count} != 7)'


@pytest.mark.parametrize('database', [f'tests/output/test_duplicates_{f}.db' for f in [1, 2]], indirect=True)
def test_input_duplicates(database, reader_cls):
    flag = int(database.path.stem[-1])
    expected = 7 if flag == 1 else 8

    database.prefer_mode = flag
    database.create('tests/input/ProstateX-duplicates', max_workers=1, reader_cls=reader_cls)

    with sqlite3.connect(database.path) as conn:
        count = conn.execute('SELECT COUNT(*) FROM DATA;').fetchone()[0]
        assert count > 0, f'{database.path} contains no data ({count} > 0)'
        assert count == expected, f'{database.path} contains an unexpected amount of data ({count} != {expected})'


@pytest.mark.parametrize('database', ['tests/output/test_temp.db'], indirect=True)
@pytest.mark.skipif(not os.path.exists('tests/input/temp') or len(os.listdir('tests/input/temp')) == 0,
                    reason='gitignored tests/input/temp directory is empty')
def test_input_temp(database):
    pytest.skip()
