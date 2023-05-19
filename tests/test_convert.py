import shutil

import pytest

from dicomselect.database import Database


def test_plan():
    shutil.rmtree('tests/output/mha', ignore_errors=True)
    db = Database('tests/output_expected/test.db')
    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    plan = db.plan('{patient_id}/prostateX_{protocol_name}_{acquisition_date}', query_0000, query_0001)
    plan.target_dir = 'tests/output'
    plan.overwrite_existing = True
    plan.print()
    plan.execute(max_workers=1)
    # TODO: proper tests for conversion
