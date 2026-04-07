from dicomselect import version as module_version
from importlib.metadata import version as setup_version


def test_version():
    assert setup_version('dicomselect') == module_version
    