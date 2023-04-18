from pathlib import Path
from datetime import datetime
from typing import List

import pydicom
import SimpleITK as sitk


dcm_tags = {  # Attributes
    "0008|0005": "SpecificCharacterSet",
    "0008|0008": "ImageType",
    "0008|0012": "InstanceCreationDate",
    "0008|0013": "InstanceCreationTime",
    "0008|0016": "SOPClassUID",
    "0008|0018": "SOPInstanceUID",
    "0008|0020": "StudyDate",
    "0008|0021": "SeriesDate",
    "0008|0022": "AcquisitionDate",
    "0008|0023": "ContentDate",
    "0008|0030": "StudyTime",
    "0008|0031": "SeriesTime",
    "0008|0032": "AcquisitionTime",
    "0008|0033": "ContentTime",
    "0008|0050": "AccessionNumber",
    "0008|0060": "Modality",
    "0008|0070": "Manufacturer",
    "0008|1010": "StationName",
    "0008|1030": "StudyDescription",
    "0008|103e": "SeriesDescription",
    "0008|1040": "InstitutionalDepartmentName",
    "0008|1090": "ManufacturersModelName",
    "0010|0020": "PatientID",
    "0010|0030": "PatientsBirthDate",
    "0010|0040": "PatientsSex",
    "0010|1010": "PatientsAge",
    "0010|21b0": "AdditionalPatientHistory",
    "0012|0062": "PatientIdentityRemoved",
    "0012|0063": "DeidentificationMethod",
    "0018|0015": "BodyPartExamined",
    "0018|0020": "ScanningSequence",
    "0018|0021": "SequenceVariant",
    "0018|0022": "ScanOptions",
    "0018|0023": "MRAcquisitionType",
    "0018|0024": "SequenceName",
    "0018|0050": "SliceThickness",
    "0018|0080": "RepetitionTime",
    "0018|0081": "EchoTime",
    "0018|0083": "NumberofAverages",
    "0018|0084": "ImagingFrequency",
    "0018|0085": "ImagedNucleus",
    "0018|0087": "MagneticFieldStrength",
    "0018|0088": "SpacingBetweenSlices",
    "0018|0089": "NumberofPhaseEncodingSteps",
    "0018|0091": "EchoTrainLength",
    "0018|0093": "PercentSampling",
    "0018|0094": "PercentPhaseFieldofView",
    "0018|1000": "DeviceSerialNumber",
    "0018|1030": "ProtocolName",
    "0018|1310": "AcquisitionMatrix",
    "0018|1312": "InplanePhaseEncodingDirection",
    "0018|1314": "FlipAngle",
    "0018|1315": "VariableFlipAngleFlag",
    "0018|5100": "PatientPosition",
    "0018|9087": "Diffusionbvalue",
    "0020|000d": "StudyInstanceUID",
    "0020|000e": "SeriesInstanceUID",
    "0020|0010": "StudyID",
    "0020|0032": "ImagePositionPatient",
    "0020|0037": "ImageOrientationPatient",
    "0020|0052": "FrameofReferenceUID",
    "0020|1041": "SliceLocation",
    "0028|0002": "SamplesperPixel",
    "0028|0010": "Rows",
    "0028|0011": "Columns",
    "0028|0030": "PixelSpacing",
    "0028|0100": "BitsAllocated",
    "0028|0101": "BitsStored",
    "0028|0106": "SmallestImagePixelValue",
    "0028|0107": "LargestImagePixelValue",
    "0028|1050": "WindowCenter",
    "0028|1051": "WindowWidth",
    "0040|0244": "PerformedProcedureStepStartDate",
    "0040|0254": "PerformedProcedureStepDescription"
}


class Dossier:
    def __init__(self, input_dir: Path, dcm_dir: Path, dcms: list):
        self.dcm_dir = Path(dcm_dir)
        self.files = None
        self.sample = dcms[-1]
        self.sample_path = str(input_dir / dcm_dir / self.sample)
        self.dcms = dcms
        self._headers = None

    def __len__(self):
        return len(self.dcms)

    def is_valid(self):
        try:
            pydicom.dcmread(self.sample_path, specific_tags=['0x00080005'])
        except:
            try:
                ifr = sitk.ImageFileReader()
                ifr.LoadPrivateTagsOn()
                ifr.SetFileName(self.sample_path)
                ifr.ReadImageInformation()
            except:
                return False
        return True

    @property
    def headers(self):
        if not self._headers:
            self._headers = self._dossier_to_row()
        return self._headers

    @staticmethod
    def get_pydicom_value(data: pydicom.dataset.FileDataset, key: str):
        key = '0x' + key.replace('|', '')
        if key in data:
            result = data[key]
            return result.value if not result.is_empty else None
        return None

    def _dossier_to_row(self):
        ifr = sitk.ImageFileReader()
        ifr.LoadPrivateTagsOn()
        try:
            dcm = pydicom.dcmread(self.sample_path)
            get_metadata = lambda key: self.get_pydicom_value(dcm, key)
        except:
            try:
                ifr.SetFileName(self.sample_path)
                ifr.ReadImageInformation()
                get_metadata = lambda key: ifr.GetMetaData(key)
            except Exception as e:
                print(f"EXCEPTION (skipping): {self.dcm_dir}")
                print(e)
                return None

        headers = {'SeriesLength': len(self), 'Path': str(self.dcm_dir), 'Sample': self.sample}
        for key, header in dcm_tags.items():
            try:
                header = header.replace(' ', '_').strip()
                val = get_metadata(key)
                try:
                    if 'Date' in header:
                        val = datetime(int(val[:4]), int(val[4:6]), int(val[6:]))
                    # if 'Time' in header:
                    #     return f'{val[0:2]}:{val[2:4]}:{val[4:6]}.{int(val[7:])}'
                finally:
                    val = val.strip()
                headers[header] = val
            except:
                headers[header] = None

        return headers
