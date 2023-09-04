import filecmp
import shutil
from pathlib import Path

import pytest
import SimpleITK as sitk

from dicomselect import Database, DICOMImageReader
from dicomselect.convert import LOG_FILENAME


@pytest.fixture(params=[1, 4])
def query(request):
    output = Path('tests/output')
    output_expected = Path('tests/output_expected')
    if output.exists():
        shutil.rmtree(output)
    output.mkdir()
    shutil.copytree(output_expected / 'convert', output / 'convert_existing')

    db = Database(output_expected / 'test.db')
    with db as query:
        query_0000 = query.where('patient_id', '=', 'ProstateX-0000')
        query_0001 = query.where('patient_id', '=', 'ProstateX-0001')

    return request.param, output, output_expected, db, query_0000, query_0001


def test_plan(query):
    max_workers, output, output_expected, db, query_0000, query_0001 = query

    def setup_plan(template: str):
        plan = db.plan('{patient_id}/prostateX_{series_description}_{instance_creation_time}', query_0000, query_0001)
        plan.source_dir = Path('tests/input/ProstateX').absolute()
        plan.target_dir = (output / 'convert').absolute()
        return plan

    def execute(dirname: str, postprocessfunc=None):
        plan.target_dir = (output / dirname).absolute()
        plan_str = plan.to_string()
        with open(output_expected / f'{dirname}.to_string', encoding='utf-8', mode='r') as f:
            # f.write(plan_str)
            assert f.read() == plan_str

        plan.execute(max_workers=max_workers, postprocess_func=postprocessfunc)
        assert filecmp.dircmp(output_expected / dirname, output / dirname, ignore=[LOG_FILENAME]).diff_files == []
        with open(output_expected / dirname / LOG_FILENAME) as a:
            with open(output / dirname / LOG_FILENAME) as b:
                assert len(a.read()) == len(b.read())  # asserting on content may fail due to random ordering

    def postprocessfunc_skip(reader: DICOMImageReader):
        return False

    def postprocessfunc_noop(reader: DICOMImageReader):
        return reader.image

    def postprocessfunc_split(reader: DICOMImageReader):
        return {'_a': reader.image, '_b': reader.image, '_c': reader.image}

    plan = setup_plan('{patient_id}/prostateX_{series_description}_{instance_creation_time}')
    execute('convert')
    execute('convert_noop', postprocessfunc_noop)
    execute('convert_skip', postprocessfunc_skip)
    execute('convert_split', postprocessfunc_split)
    with pytest.raises(AssertionError):
        execute('convert_existing')
    plan.source_dir =  Path('tests/input/ProstateX-missing').absolute()
    with pytest.raises(ValueError):
        execute('convert_missing')
