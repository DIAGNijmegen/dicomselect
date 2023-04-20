import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from os import PathLike
from pathlib import Path
from typing import Callable, Dict

import pandas as pd
import pydicom
from picai_prep.dcm2mha import DICOMImageReader
from pyparsing import Optional
from tqdm import tqdm

from dicomselect.constants import DEFAULT_DICOM_TAGS


class DatabaseBuilder:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).resolve()
        self._dcm_tags = DEFAULT_DICOM_TAGS
        self._errors = []

    def create(self, data_dir: PathLike, max_workers: int = 4, additional_dicom_tags: Optional[Dict[str, str]] = None):
        """Build a database from DICOMs in subdirectories of data_dir."""
        self._errors = []
        if additional_dicom_tags is not None:
            self._dcm_tags |= additional_dicom_tags

        data_dir = Path(data_dir).resolve()
        curr_dir = os.getcwd()
        os.chdir(data_dir)  # is this necessary?

        print(f"Creating database from DICOMs subdirectories of {data_dir}. Collecting all subdirectories...")

        rows = []
        subdirectories = list(data_dir.glob('**'))

        with tqdm(total=len(subdirectories)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(self._thread_execute_dir, path): path for path in subdirectories}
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

    def _create_row(self, path: Path) -> Dict[str, str]:
        try:
            reader = DICOMImageReader(path)
            metadata = reader.metadata
            metadata["Path"] = str(path)
            return metadata
        except Exception as e:
            self._errors.append(f'Unexpected: {path}\n\t{str(e)}')
            return dict()
