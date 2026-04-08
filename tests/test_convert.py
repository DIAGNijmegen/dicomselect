# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import filecmp
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from dicomselect import Database
from dicomselect.readers import Reader
from dicomselect.convert import LOG_FILENAME, Plan
from dicomselect.readers import DICOMImageReader
from dicomselect.readers.reader import Data


@pytest.fixture(scope="session")
def execute():
    db_path = Path("tests/output_expected/test.db")
    db_path.parent.mkdir(exist_ok=True)
    db = Database(db_path)
    db.create("tests/input/ProstateX", max_workers=4)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM DATA;").fetchone()[0]
        assert count == 111, f"{db_path} does not contain 111 items!"

    output_path = Path("tests/output")
    if output_path.exists():
        shutil.rmtree(output_path)
    output_path.mkdir()

    output_expected_path = db.path.parent
    shutil.copytree(output_expected_path / "convert", output_path / "convert_existing")

    with db as query:
        query_0000 = query.where("patient_id", "=", "ProstateX-0000")
        query_0001 = query.where("patient_id", "=", "ProstateX-0001")

    plan = db.plan(
        "{patient_id}/prostateX_{series_description}_{instance_creation_time}",
        query_0000,
        query_0001,
    )
    plan.target_dir = output_path / "convert"

    def execute(dirname: str, reader_cls: type[Reader] = DICOMImageReader):
        plan.target_dir = (output_path / dirname).absolute()
        plan_str = plan.to_string()
        with open(
            output_expected_path / f"{dirname}.to_string.txt",
            encoding="utf-8",
            mode="r",
        ) as f:
            expected_str = f.read()
            assert len(expected_str[expected_str.find("├──") :]) == len(
                plan_str[plan_str.find("├──") :]
            ), "to_string"

        plan.execute(reader_cls=reader_cls, max_workers=1)
        assert (
            filecmp.dircmp(
                output_expected_path / dirname,
                output_path / dirname,
                ignore=[LOG_FILENAME],
            ).diff_files
            == []
        ), "dircmp"

        output_log = output_expected_path / dirname / LOG_FILENAME
        assert not output_log.exists() ^ plan.log_path.exists(), "exists"
        if output_log.exists():
            with open(plan.log_path, encoding="utf-8", mode="r") as test:
                with open(
                    output_expected_path / dirname / LOG_FILENAME,
                    encoding="utf-8",
                    mode="r",
                ) as expected:
                    test, expected = test.read().split("\n"), expected.read().split(
                        "\n"
                    )
                    assert len(test) == len(expected), "len"
                    for i in range(0, len(test), 2):
                        if "INFO" in test[i] or i + 1 >= len(test):
                            continue
                        assert test[i + 1] == expected[i + 1], "i+1"

    return plan, execute


def test_convert(plan_execute):
    plan, execute_func = plan_execute
    execute_func("convert")


def test_convert_skip(plan_execute, reader_cls):
    class SkipDICOMImageReader(reader_cls):
        def convert(self, data: Data) -> dict[str, Data]:
            return {}

    plan, execute_func = plan_execute
    execute_func("convert_skip", reader_cls=SkipDICOMImageReader)


def test_convert_split(plan_execute, reader_cls):
    class SplitDICOMImageReader(reader_cls):
        def convert(self, data: Data) -> dict[str, Data]:
            return {"_a": data, "_b": data, "_c": data}

    plan, execute_func = plan_execute
    execute_func("convert_split", reader_cls=SplitDICOMImageReader)


def test_convert_existing(plan_execute):
    plan, execute_func = plan_execute
    execute_func("convert_existing")


def test_convert_missing(plan_execute):
    plan, execute_func = plan_execute
    plan.source_dir = "tests/input/ProstateX-missing"
    with pytest.raises(RuntimeError):
        execute_func("convert_missing")


@pytest.mark.skipif(
    not os.path.exists("tests/input/temp") or len(os.listdir("tests/input/temp")) == 0,
    reason="gitignored tests/input/temp directory is empty",
)
def test_convert_temp():
    try:
        db_path = Path("tests/output/test_temp.db")
        os.remove(db_path)
        db = Database(db_path)
        db_path.parent.mkdir(exist_ok=True)
        db.verify_dcm_filenames = False
        db.create("tests/input/temp", max_workers=4)
    except Exception as e:
        pytest.skip(
            f"test failed, run test_create.test_input_temp for details ({str(e)})"
        )
    else:
        with db as query:
            query_0000 = query.where("patient_id", "=", "10016")
            query_0001 = query.where("patient_id", "=", "10051")

            if query_0000.count == 0 and query_0001.count == 0:
                pytest.skip("query contains no items")

        target_dir = Path("tests/output/convert_temp")
        if target_dir.exists():
            shutil.rmtree(target_dir)

        plan = db.plan(
            "{patient_id}/temp_{series_description}_{sequence_name}",
            query_0000,
            query_0001,
        )
        plan.target_dir = target_dir

        plan.to_string()
        plan.execute(max_workers=1)
