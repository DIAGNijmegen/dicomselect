from dicomselect.database import Database


def test_create():
    db = Database('./output/test.db')
    db.create('./input/input_dir', max_workers=4)
