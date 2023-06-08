from dicomselect.__version__ import __version__
from setup import version


def test_version():
    assert version == __version__
    