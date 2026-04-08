# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

from dicomselect import version as module_version
from importlib.metadata import version as setup_version


def test_version():
    assert setup_version('dicomselect') == module_version
    