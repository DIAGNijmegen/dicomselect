import sqlite3, os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Union, List

from tqdm import tqdm

PathLike = Union[str, bytes, os.PathLike]


def create_database(input_dir: PathLike, output_db: PathLike, max_workers:int=4):
    try:
        sqlite3.connect(output_db).close()

        print(f"Gathering DICOMs from {input_dir} and its subdirectories")

        dcms = dict()
        dirs = os.listdir(input_dir)
        errors: List[OSError] = []

        def walk_input(dir: Path):
            for dirpath, dirnames, filenames in os.walk(input_dir / dir, onerror=lambda e: errors.append(e)):
                for filename in [f for f in filenames if f.endswith(".dcm")]:
                    dpath = str(Path(dirpath).relative_to(input_dir))
                    dcms[dpath] = dcms.get(dpath, []) + [filename]

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            list(tqdm(executor.map(walk_input, dirs), total=len(dirs)))

        # Create Dossier items
        dossiers = []
        for subpath, filenames in dcms.items():
            dossiers.append(Dossier(self._archive_dir, subpath, filenames))

        print(f"Creating database from {len(dossiers)} DICOM directories")

        rows = []

        def process_dossier(dossier):
            headers = dossier.headers
            if headers:
                rows.append(dossier.headers)

        with concurrent.futures.ThreadPoolExecutor(self._threads) as executor:
            list(tqdm(executor.map(process_dossier, dossiers), total=len(dossiers)))

        click.echo(f"Writing {len(rows)} rows to SQL database.")

        df_dossiers = pd.DataFrame.from_dict(rows, orient='columns')
        df_inputpath = pd.DataFrame({'Input': str(self._archive_dir)}, index=[0])

        conn = sqlite3.connect(self._db_file, timeout=60)
        with conn:
            df_inputpath.to_sql(name=TABLE_PATH, con=conn, if_exists='replace')
            df_dossiers.to_sql(name=TABLE_DOSSIERS, con=conn, if_exists='replace')

        click.echo(f"Database created at {self._db_file}")
    except Exception as e:
        click.echo(f'Error: {str(e)}')