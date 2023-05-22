import shutil

import pytest

from dicomselect import Database, load_plan


def test_plan():
    shutil.rmtree('tests/output')
    db = Database('tests/output_expected/test.db')
    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    plan = db.plan('{patient_id}/prostateX_{protocol_name}_{acquisition_date}', query_0000, query_0001)
    plan.target_dir = 'tests/output/convert'
    plan.overwrite_existing = True
    plan.print()
    plan.save_as('tests/output')
    plan_loaded = load_plan('tests/output')
    plan_loaded.save_as('tests/output/dicomselect_conversion_plan_loaded')

    plan_json_expected = 'tests/output_expected/dicomselect_conversion_plan.json'
    plan_json_1 = 'tests/output/dicomselect_conversion_plan.json'
    plan_json_2 = 'tests/output/dicomselect_conversion_plan_loaded.json'
    with open(plan_json_expected, 'rb') as f1, open(plan_json_1, 'rb') as f2, open(plan_json_2, 'rb') as f3:
        while True:
            byte1 = f1.read(1)
            byte2 = f2.read(1)
            byte3 = f3.read(1)
            if byte1 != byte2 or byte1 != byte3:
                raise AssertionError("Files are not equal")
            if not byte1:
                break

    plan.execute(max_workers=1)
    # TODO: proper tests for conversion
