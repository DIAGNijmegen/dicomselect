import os
import sqlite3
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from os import PathLike
from pathlib import Path
from typing import Callable, Dict, List

import pandas as pd
import pydicom
import SimpleITK as sitk
from pyparsing import Optional
from tqdm import tqdm

from dicomselect.constants import DEFAULT_DICOM_TAGS


class DatabaseBuilder:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).resolve()
        self._dcm_tags = DEFAULT_DICOM_TAGS
        self._errors = []

    def create(self, data_dir: PathLike, max_workers: int = 4, additional_dicom_tags: Optional[Dict[str, str]] = None):
        """Build a database from DICOMs in data_dir and its subdirectories."""
        self._errors = []
        if additional_dicom_tags is not None:
            self._dcm_tags |= additional_dicom_tags

        data_dir = Path(data_dir).resolve()
        curr_dir = os.getcwd()
        os.chdir(data_dir)  # is this necessary?

        print(f"Creating database from DICOMs in {data_dir} and its subdirectories")

        rows = []
        dirs = list(data_dir.glob('*'))

        with tqdm(total=len(dirs)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(self._thread_execute_dir, path): path for path in dirs}
            for future in as_completed(futures):
                try:
                    rows.extend(future.result())
                except:
                    self._errors.append(future.exception())
                pbar.update()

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
