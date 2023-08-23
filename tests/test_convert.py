import json
import shutil
from pathlib import Path

import pytest
import SimpleITK as sitk

from dicomselect import Database, load_plan


def test_plan():
    output = Path('tests/output')
    output_expected = Path('tests/output_expected')
    if output.exists():
        shutil.rmtree(output)
    output.mkdir()

    db = Database(output_expected / 'test.db')
    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    plan = db.plan('{patient_id}/prostateX_{protocol_name}_{acquisition_date}', query_0000, query_0001)
    plan.source_dir = Path('tests/input/ProstateX').absolute()
    plan.target_dir = (output / 'convert').absolute()
    plan.overwrite_existing = True
    plan.to_string()

    plan.execute(max_workers=1)

    def postprocessfunc_skip(image: sitk.Image):
        return False

    plan.target_dir = (output / 'convert_skip').absolute()
    plan.execute(max_workers=1, postprocess_func=postprocessfunc_skip)

    # TODO: verify output

    def postprocessfunc_split(image: sitk.Image):
        return {'_a': image, '_b': image, '_c': image}

    plan.target_dir = (output / 'convert_split').absolute()
    plan.execute(max_workers=1, postprocess_func=postprocessfunc_split)

    # TODO: verify output
