from dicomselect.database import Database


def test_select_simple():
    db = Database('tests/output/test.db')
    with db as query:
        study_date = query.where('StudyDate', '=', '20110707')
        study_date_regexp = query.where('StudyDate', 'REGEXP', '20110707')
        study_date_between = query.where('StudyDate', 'BETween', '20110707', '20110708')
        study_date_in = query.where('StudyDate', 'in', '20110707', '20110708')
        patient_id = query.where('PatientID', '=', 'ProstateX-0001').info()
        # union = study_date.union(patient_id)
        pass
    query = db.open()
    query.where('StudyDate', '=', '20110707')
    db.close()
