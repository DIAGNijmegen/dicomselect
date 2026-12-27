# SPDX-License-Identifier: Apache-2.0

import pytest

from dicomselect.readers.dicom.tags import DICOMTag


@pytest.mark.parametrize('age, expected', [
    ('007Y', '7'), ('7Y', '7'), ('42Y', '42'), ('000Y', '0'),
    ('018M', '1.5'), ('18M', '1.5'),
    ('026W', '0.5'), ('26W', '0.5'),
    ('001D', str(1 / 365)), ('1D', str(1 / 365)),
    ('', ''),
])
def test_patient_age(age, expected):
    assert DICOMTag('0010|1010').convert(age) == expected


@pytest.mark.parametrize('age', ['Y', '007', '007X', '7X', '-1Y', '007Yextra'])
def test_invalid_patient_age(age):
    with pytest.raises(ValueError):
        DICOMTag('0010|1010').convert(age)
