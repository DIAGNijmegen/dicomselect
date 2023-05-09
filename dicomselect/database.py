import os
import re
import shutil
import binascii
import sqlite3
import tempfile
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from os import PathLike
from pathlib import Path
from typing import Dict, Tuple, Callable, Optional

import pandas as pd
from tqdm import tqdm
import SimpleITK as sitk

from dicomselect.query import Query
from dicomselect.queryfactory import QueryFactory
from dicomselect.reader import DICOMImageReader

database_version = '0.2.0'


class Database:
    def __init__(self, db_path: PathLike):
        self._db_path = Path(db_path).absolute()
        if self._db_path.is_dir() or self._db_path.suffix != '.db':
            raise IsADirectoryError('Provide a file path with as extension, .db')
        self._errors = []
        self._conn: sqlite3.Connection = None
        self._query_factory: QueryFactory = None

    @property
    def version(self) -> str:
        if self._db_path.exists():
            cursor = sqlite3.connect(self._db_path, timeout=10)
            return cursor.execute('SELECT version FROM meta').fetchone()[0]
        return database_version

    def __enter__(self) -> Query:
        return self.open()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def open(self) -> Query:
        with open(self._db_path, "rb") as f:
            file_header = binascii.hexlify(f.read(16)).decode("utf-8")
        # official sqlite3 file header
        if not file_header.startswith("53514c69746520666f726d6174203300"):
            sqlite3.DatabaseError(f'{self._db_path} does not appear to be a valid database')

        db_version = database_version.split('.')
        this_db_version = self.version.split('.')
        if db_version[0] != this_db_version[0]:
            raise RuntimeError(f'this database ({this_db_version}) is outdated by a major revision {db_version}')
        if db_version[1] > this_db_version[1]:
            warnings.warn(f'this database ({this_db_version}) is outdated by a minor revision {db_version}')

        self._conn = sqlite3.connect(self._db_path)
        self._query_factory = QueryFactory(self._conn)

        return self._query_factory.create_query(None)

    def close(self):
        self._conn.close()

    def convert(self, target_dir: PathLike, filepath: str, *queries: Query, max_workers: int = 4, data_dir: Optional[PathLike] = None,
                postprocess_func: Optional[Callable[[sitk.Image], sitk.Image]] = None):
        """
        Convert the results of queries to MHA files.

        Parameters
        ----------
        target_dir: PathLike
            Directory to output MHA files. To avoid mistakes, it is required the directory is empty or does not exist.
        filepath: PathLike
            Dictates the form of the directory and filename structure. Use braces along with column names to replace
            with that column value. Use forward slash to create a directory structure.
            (see Query.columns for a full list of available columns).
        queries: Query
            The results of the query object will be converted to MHA.
        data_dir: PathLike
            Directory to draw DICOM files from. If None, defaults to the same directory when using Database.create.
        postprocess_func: Callable[[sitk.Image], sitk.Image]
            Postprocessing function prior to conversion. Accepts a sitk.Image and expects a sitk.Image.

        Returns
        -------
        A list of paths which failed to convert. Recommend to use with Query.where('path', 'in', <return value>).
        """
        self._errors = []
        if filepath.endswith('.mha'):
            filepath = filepath[:-4]

        # Process the arguments
        target_dir = Path(target_dir)
        if target_dir.exists():
            if not target_dir.is_dir():
                raise NotADirectoryError(f'{target_dir} is not a directory')
            with os.scandir(target_dir) as e:
                if next(e, None) is not None:
                    raise FileExistsError(f'{target_dir} is not empty.')
        else:
            target_dir.mkdir(parents=True)

        if data_dir:
            data_dir = Path(data_dir)
            if not data_dir.exists() or not data_dir.is_dir():
                raise NotADirectoryError(f'{data_dir} is not a directory')

        # Fetch relevant data from database
        with self as query:
            cols = query.columns
            requested_cols = [r.group(1) for r in re.finditer(r'{(.+?)}', filepath)]
            QueryFactory.check_if_exists('column', cols, *requested_cols)

            if not data_dir:
                data_dir = Path(self._conn.execute('SELECT datadir FROM meta').fetchone()[0])

            ids = set()
            for q in queries:
                ids = ids.union(q._ids)
            self._conn.execute('CREATE TEMPORARY TABLE convert_ids (id INTEGER)')
            self._conn.executemany('INSERT INTO convert_ids (id) VALUES (?)', [(i,) for i in ids])
            converts_fetched = self._conn.execute(f'SELECT path, {", ".join(requested_cols)} FROM data JOIN convert_ids ON data.id = convert_ids.id').fetchall()

        # Process filepaths
        converts_fetched_total = len(converts_fetched)
        converts_zfill = max(3, len(str(converts_fetched_total)))
        converts: Dict[str, str] = dict()
        for conv in converts_fetched:
            source = conv[0]
            target = filepath
            for i, col in enumerate(requested_cols, 1):
                target = target.replace('{' + col + '}', str(conv[i]))

            i = 0
            target = target + '_' + '0' * converts_zfill
            while target in converts:
                i += 1
                target = target[:-(converts_zfill + 1)] + '_' + str(i).zfill(converts_zfill)

            converts[target] = source

        # Convert
        print(f"Converting {converts_fetched_total} DICOM series from {data_dir} to {target_dir}")
        with tqdm(total=converts_fetched_total) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(self._convert_item, data_dir / source, target_dir / (target + '.mha'), postprocess_func)
                       for target, source in converts.items()]
            for _ in as_completed(futures):
                pbar.update()

        print(f"Completed conversion with {len(self._errors)} errors.")
        print(self._format_errors())
        return [source for source, _ in self._errors]

    def _convert_item(self, source: Path, target: Path, postprocess_func):
        try:
            reader = DICOMImageReader(source)

            image = reader.image
            if postprocess_func:
                image = postprocess_func(image)

            target.parent.mkdir(exist_ok=True, parents=True)
            target_tmp = target.with_name(f"tmp_{target.name}")
            sitk.WriteImage(image, target_tmp.as_posix(), useCompression=True)
            os.replace(target_tmp, target)
        except Exception as e:
            self._errors.append((source, e))

    def create(self, data_dir: PathLike, max_workers: int = 4, *additional_dicom_tags: str):
        """
        Build a database from DICOMs in subdirectories of data_dir.

        Parameters
        ----------
        data_dir: PathLike
            Directory containing .dcm data or dicom.zip data.
        max_workers
            Max number of workers for parallel execution of database creation.
        additional_dicom_tags
            See https://www.dicomlibrary.com/dicom/dicom-tags/, input any additional tags that are not included by default
            Each tag should be formatted as shown in the DICOM tag library, eg. '(0002,0000)'.
        """
        self._errors = []

        data_dir = Path(data_dir).absolute()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            temp_db = Path(temp_dir) / 'temp.db'
            subdirectories = [data_dir / path for path in os.listdir(data_dir)]

            example_metadata = None
            for subdir in subdirectories:
                try:
                    root, _ = next(self._dicoms_in_dir(subdir))
                    reader = DICOMImageReader(root, allow_raw_tags=False, *additional_dicom_tags)
                    example_metadata = reader.metadata
                    columns = ', '.join(sorted([f'{name} {dtype}' for name, dtype in reader.column_info().items()]))
                    break
                except StopIteration:
                    pass
            if example_metadata is None:
                raise sqlite3.DataError(f'No dicom data found in {data_dir}')

            cursor = sqlite3.connect(temp_db)
            cursor.execute(f'CREATE TABLE data (id INTEGER PRIMARY KEY AUTOINCREMENT, series_length INTEGER, path TEXT, {columns});')
            cursor.close()

            print(f"Creating database from DICOMs subdirectories of {data_dir}.")
            print("Collecting all subdirectories...")

            subdirectories = [data_dir / path for path in os.listdir(data_dir)]
            with tqdm(total=len(subdirectories)) as pbar, ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(self._thread_execute_dir, temp_db, path.absolute(), additional_dicom_tags) for path in subdirectories]
                for future in as_completed(futures):
                    self._errors.append(future.exception())
                    pbar.update()

            cursor = sqlite3.connect(temp_db, timeout=10)
            df_meta = pd.DataFrame({'datadir': str(data_dir), 'version': database_version}, index=[0])
            df_meta.to_sql(name='meta', con=cursor, if_exists='replace')
            cursor.close()

            if self._db_path.exists():
                os.remove(self._db_path)
            shutil.copy(temp_db, self._db_path)

            self._errors = [err for err in self._errors if err]
            print(f"Database created at {self._db_path} with {len(self._errors)} errors.")
            print(self._format_errors())

    def _format_errors(self):
        return "\t" + "\n\t".join([str(e) for e in self._errors if e])

    def _dicoms_in_dir(self, subdir: Path) -> Tuple[Path, Path]:
        for root, _, filenames in os.walk(subdir, onerror=lambda err: self._errors.append(err)):
            if any([file.endswith('.dcm') for file in filenames]) or 'dicom.zip' in filenames:
                rel_path = Path(root).relative_to(subdir.parent)
                yield root, rel_path

    def _metadata_in_dir(self, subdir: Path, *additional_tags: str):
        for root, rel_path in self._dicoms_in_dir(subdir):
            metadata = dict()
            try:
                reader = DICOMImageReader(root, allow_raw_tags=False, *additional_tags)
                metadata = reader.metadata
                metadata["series_length"] = len(reader.dicom_slice_paths)
                metadata["path"] = str(rel_path)
            except BaseException as e:
                self._errors.append(str(e))
            if metadata:
                yield metadata

    def _thread_execute_dir(self, db: Path, subdir: Path, additional_tags: Dict[str, str]):
        with sqlite3.connect(db, timeout=10, check_same_thread=False) as conn:
            df_rows = pd.DataFrame.from_dict(list(self._metadata_in_dir(subdir, additional_tags)), orient='columns')
            df_rows.to_sql(name='data', con=conn, if_exists='append', index=False)
