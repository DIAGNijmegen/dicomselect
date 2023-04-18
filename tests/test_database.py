from dicomselect.database import create_database


def test_create():
    create_database('./input/input_dir', './output/test.db')
