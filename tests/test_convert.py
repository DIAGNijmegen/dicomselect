from time import time

import pytest

from dicomselect.database import Database


def test_convert():
    db = Database('tests/output/test.db')
    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    db.convert('tests/output/mha', '{patient_id}/prostateX_{patients_age}_{acquisition_date}', query_0000, query_0001)