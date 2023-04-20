from dicomselect.database import DatabaseBuilder


def test_create():
    db = DatabaseBuilder('./output/test.db')
    db.create('./input/input_dir', max_workers=4)
