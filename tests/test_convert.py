import filecmp
import shutil
from pathlib import Path

import pytest
import SimpleITK as sitk

from dicomselect import Database, DICOMImageReader


def test_plan():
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

    plan = db.plan('{patient_id}/prostateX_{protocol_name}_{acquisition_date}', query_0000, query_0001)
    plan.source_dir = Path('tests/input/ProstateX').absolute()
    plan.target_dir = (output / 'convert').absolute()
    plan.overwrite_existing = True

    def execute(dirname: str, postprocessfunc=None):
        plan.target_dir = (output / dirname).absolute()
        with open(output_expected / f'{dirname}.to_string') as f:
            assert f.read() == plan.to_string()

        plan.execute(max_workers=2, postprocess_func=postprocessfunc)
        assert filecmp.dircmp(output_expected / dirname, output / dirname).diff_files == []

    def postprocessfunc_skip(reader: DICOMImageReader):
        return False
    def postprocessfunc_noop(reader: DICOMImageReader):
        return reader.image
    def postprocessfunc_split(reader: DICOMImageReader):
        return {'_a': reader.image, '_b': reader.image, '_c': reader.image}

    execute('convert')
    # execute('convert_noop', postprocessfunc_noop)
    # execute('convert_skip', postprocessfunc_skip)
    # execute('convert_split', postprocessfunc_split)
    # with pytest.raises(FileExistsError):
    #     execute('convert_existing')
    plan.source_dir =  Path('tests/input/ProstateX-missing').absolute()
    execute('convert_missing')
