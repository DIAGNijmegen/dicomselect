from dicomselect.database import Database


def test_select():
    db = Database('./output/test.db')
    with db as s:
        pass

