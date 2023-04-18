import sqlite3, os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Union, List, Dict

from tqdm import tqdm
import pandas as pd

PathLike = Union[str, bytes, os.PathLike]


def _create_row(relative_path: Path, filenames: List[str], prefer_zip: bool):
    columns = dict()

    path = relative_path
    dcms, zip = [], []
    for file in filenames:
        if file.endswith('.dcm'):
            dcms.append(file)
        elif file.endswith('.zip'):
            zip.append(file)



def create_database(input_dir: PathLike, output_db: PathLike, max_workers: int = 4, prefer_zip: bool = True, **additional_tags: Dict[str, str]):
    try:
        all_tags = dcm_tags | additional_tags

        input_dir, output_db = Path(input_dir), Path(output_db)
        assert input_dir.is_dir(), NotADirectoryError(f'{input_dir} is not a directory')
        assert not output_db.is_dir(), IsADirectoryError(f'{output_db} is a directory')

        sqlite3.connect(output_db).close()

        print(f"Creating database from DICOMs in {input_dir} and its subdirectories")

        rows = []
        dirs = os.listdir(input_dir)
        errors: List[Exception] = []

        def walk_input(dir: Path):
            r = []
            for dirpath, dirnames, filenames in os.walk(input_dir / dir, onerror=lambda err: errors.append(err)):
                r.append(_create_row(Path(dirpath).relative_to(input_dir), filenames, prefer_zip))
            return r

        with tqdm(total=len(dirs)) as progress:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {executor.submit(walk_input, dir): dir for dir in dirs}
                for future in as_completed(futures):
                    exc = future.exception()
                    if not exc:
                        rows.append(future.result())
                    else:
                        errors.append(exc)
                    progress.update(1)

        # print(f"Creating database from {len(dossiers)} DICOM directories")

        rows = []

        def process_dossier(dossier):
            headers = dossier.headers
            if headers:
                rows.append(dossier.headers)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            list(tqdm(executor.map(process_dossier, dossiers), total=len(dossiers)))

        print(f"Writing {len(rows)} rows to SQL database: {output_db}")

        df_dossiers = pd.DataFrame.from_dict(rows, orient='columns')
        df_inputpath = pd.DataFrame({'Input': str(input_dir)}, index=[0])

        conn = sqlite3.connect(output_db, timeout=60)
        with conn:
            df_inputpath.to_sql(name=TABLE_PATH, con=conn, if_exists='replace')
            df_dossiers.to_sql(name=TABLE_DOSSIERS, con=conn, if_exists='replace')

        print(f"Database created at {output_db}")
    except Exception as e:
        print(f'Error: {str(e)}')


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
