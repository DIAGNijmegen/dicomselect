import os
import shutil
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from os import PathLike
from pathlib import Path
from typing import Dict

import pandas as pd
from tqdm import tqdm

from dicomselect.reader import DICOMImageReader
from dicomselect.constants import DEFAULT_DICOM_TAGS
from dicomselect.select1 import Select


class Database:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).absolute()
        self._errors = []

    def __enter__(self):
        self._cursor = sqlite3.connect(self._db_path)
        self._cursor.execute('DROP TABLE IF EXISTS FILTER')
        self._cursor.execute('CREATE TABLE FILTER (id INTEGER PRIMARY KEY, filtered BOOL DEFAULT 0, FOREIGN KEY(id) REFERENCES DATA(id));')
        self._cursor.execute('INSERT INTO FILTER (id) SELECT id FROM DATA;')
        return Select(self._cursor)

    def __exit__(self, exc_type, exc_val, exc_tb):
        # self._cursor.execute('DROP TABLE FILTER IF EXISTS')
        self._cursor.close()

    def create(self, data_dir: PathLike, max_workers: int = 4, **additional_dicom_tags: Dict[str, str]):
        """Build a database from DICOMs in subdirectories of data_dir."""
        self._errors = []

        data_dir = Path(data_dir).absolute()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            temp_db = Path(temp_dir) / 'temp.db'
            cursor = sqlite3.connect(temp_db)
            dicom_tags = set((DEFAULT_DICOM_TAGS | additional_dicom_tags).values())
            bonus_dicom_tags = {'SeriesLength', 'Path', 'ImageDirection', 'SpacingInPlane'}
            columns = ', '.join([f'{c} TEXT' for c in dicom_tags.union(bonus_dicom_tags)])
            cursor.execute(f'CREATE TABLE DATA (id INTEGER PRIMARY KEY AUTOINCREMENT, {columns});')
            cursor.close()

            print(f"Creating database from DICOMs subdirectories of {data_dir}. Collecting all subdirectories...")

            subdirectories = [data_dir / path for path in os.listdir(data_dir)]
            with tqdm(total=len(subdirectories)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(self._thread_execute_dir, temp_db, path.absolute(), additional_dicom_tags) for path in subdirectories[:2]]
                for future in as_completed(futures):
                    self._errors.append(future.exception())
                    pbar.update()

            cursor = sqlite3.connect(temp_db, timeout=10)
            df_meta = pd.DataFrame({'DataDirectory': str(data_dir)}, index=[0])
            df_meta.to_sql(name='META', con=cursor, if_exists='replace')
            cursor.close()

            os.remove(self._db_path)
            shutil.copy(temp_db, self._db_path)

            print(f"Database created at {self._db_path} with {len(self._errors)} errors.")
            for e in self._errors:
                if e:
                    print('\t' + str(e))

    def _thread_execute_dir(self, db: Path, subdir: Path, additional_tags: Dict[str, str]):
        rows = []
        for dirpath, dirnames, filenames in os.walk(subdir, onerror=lambda err: self._errors.append(err)):
            if any([file.endswith('.dcm') for file in filenames]) or 'dicom.zip' in filenames:
                rel_path = Path(dirpath).relative_to(subdir.parent)
                metadata = dict()
                try:
                    reader = DICOMImageReader(dirpath, allow_raw_tags=False, **additional_tags)
                    metadata = reader.metadata
                    metadata["SeriesLength"] = len(reader.dicom_slice_paths)
                    metadata["Path"] = str(rel_path)
                except BaseException as e:
                    self._errors.append(str(e))
                if metadata:
                    rows.append(metadata)

        cursor = sqlite3.connect(db, timeout=10, check_same_thread=False)
        df_rows = pd.DataFrame.from_dict(rows, orient='columns')
        df_rows.to_sql(name='DATA', con=cursor, if_exists='append', index=False)
        cursor.close()
