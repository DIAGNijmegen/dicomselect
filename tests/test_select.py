from dicomselect.database import Database


def test_select():
    db = Database('./output/test.db')
    with db as selection:
        selection.where('patient10000', 'PatientID', '=', '10000')
        pass

