import io
import os
import sqlite3
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Dict, Callable

import SimpleITK as sitk
import pandas as pd
import pydicom
from tqdm import tqdm

from dicomselect.utils import PathLike


class Database:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).resolve()
        self._dcm_tags = dcm_tags
        self._errors = []

    def create(self, data_dir: PathLike, max_workers: int = 4, **additional_tags: Dict[str, str]):
        self._errors = []
        self._dcm_tags = dcm_tags | additional_tags

        data_dir = Path(data_dir).resolve()
        curr_dir = os.getcwd()
        os.chdir(data_dir)

        print(f"Creating database from DICOMs in {data_dir} and its subdirectories")

        rows = []
        dirs = [Path(str(dir)).resolve() for dir in os.listdir(data_dir)]

        with tqdm(total=len(dirs)) as progress:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {executor.submit(self._thread_execute_dir, dir): dir for dir in dirs}
                for future in as_completed(futures):
                    try:
                        rows.extend(future.result())
                    except:
                        self._errors.append(future.exception())
                    progress.update()

        df_rows = pd.DataFrame.from_dict(rows, orient='columns')
        df_meta = pd.DataFrame({'DataDirectory': str(data_dir)}, index=[0])

        conn = sqlite3.connect(self._db_path, timeout=60)
        with conn:
            df_rows.to_sql(name='DATA', con=conn, if_exists='replace')
            df_meta.to_sql(name='META', con=conn, if_exists='replace')

        print(f"Database created at {self._db_path} with {len(self._errors)} errors.")
        for e in self._errors:
            print('\t' + str(e))
        os.chdir(curr_dir)


    @staticmethod
    def get_pydicom_value(data: pydicom.dataset.FileDataset, key: str):
        key = '0x' + key.replace('|', '')
        if key in data:
            result = data[key]
            return result.value if not result.is_empty else None
        return None

    def _get_metadata(self, get_func: Callable[[str], str]):
        columns = dict()
        for key, header in self._dcm_tags.items():
            try:
                header = header.replace(' ', '_').strip()
                val = str(get_func(key)).strip()
                # try:
                #     if 'Date' in header:
                #         val = datetime(int(val[:4]), int(val[4:6]), int(val[6:]))
                #     # if 'Time' in header:
                #     #     return f'{val[0:2]}:{val[2:4]}:{val[4:6]}.{int(val[7:])}'
                # except:
                #     pass
                columns[header] = val
            except:
                columns[header] = ''

        return columns

    def _create_row(self, relative_path: Path, filenames: List[str]) -> Dict[str, str]:
        try:
            dcms = []
            zip = ''
            for file in filenames:
                if file.endswith('.dcm'):
                    dcms.append(file)
                elif file == 'dicom.zip':
                    zip = file

            if len(dcms) == 0 and not zip:
                return dict()

            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
                if zip:
                    with zipfile.ZipFile(relative_path / zip, 'r', allowZip64=True) as z:
                        dcms = z.namelist()
                        dcm_path = z.extract(dcms[-1], temp_dir)
                else:
                    dcm_path = relative_path / dcms[-1]

                columns: Dict[str, str] = {'SeriesLength': str(len(dcms)), 'Path': str(relative_path)}

                try:
                    ifr = sitk.ImageFileReader()
                    ifr.LoadPrivateTagsOn()
                    ifr.SetFileName(dcm_path)
                    ifr.ReadImageInformation()
                    get_metadata = lambda key: ifr.GetMetaData(key)
                    columns['Shape'] = str(ifr.GetSize())
                except:
                    try:
                        data = pydicom.dcmread(dcm_path)
                        get_metadata = lambda key: self.get_pydicom_value(data, key)
                        columns['Shape'] = str(data.pixel_array.shape)
                    except Exception as e:
                        self._errors.append(f'Skipped: {relative_path}\n\t{str(e)}')

                columns.update(self._get_metadata(get_metadata))
        except Exception as e:
            self._errors.append(f'Unexpected: {relative_path}\n\t{str(e)}')
            return dict()
        else:
            return columns

    def _thread_execute_dir(self, subdir: Path):
        r = []
        for dirpath, dirnames, filenames in os.walk(subdir, onerror=lambda err: self._errors.append(err)):
            row = self._create_row(Path(dirpath).relative_to(subdir.parent), filenames)
            if row:
                r.append(row)
        return r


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
