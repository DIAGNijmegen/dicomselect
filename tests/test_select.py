from dicomselect.database import Database


def test_select_simple():
    db = Database('./output/test.db')
    with db as query:
        query.where('StudyDate', '=', '20110707')

