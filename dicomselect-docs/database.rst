Creating your database
---------------------------

Build a database of DICOM data header information, a database file (.db).
The create function initializes the database using DICOM data from a specified directory.

.. code-block:: python

    from dicomselect import Database
    from pathlib import Path

    # Specify the path for the database file
    db_path = Path('path/to/example.db')

    # Initialize the Database object with the specified path
    db = Database(db_path)

    # Create the .db file using DICOM data from the provided dataset directory
    db.create('path/to/dataset/')

Custom reader
-------------

By default, ``db.create()`` uses :class:`~dicomselect.readers.dicom.reader.DICOMImageReader` to read DICOM files.
You can customise the behaviour by subclassing it and passing the result as ``reader_cls``.

The example below enables pydicom for both metadata and image reading, which allows collecting nested dicom tags. It collects all raw DICOM tags,
and the additional (``RadiopharmaceuticalInformationSequence``):

.. code-block:: python

    from dicomselect import Database, ReaderPreferMode, DICOMImageReader
    from pathlib import Path

    class MyDICOMReader(DICOMImageReader):
        def __init__(self, file, is_zip=False):
            super().__init__(
                file,
                is_zip=is_zip,
                allow_raw_tags=True,
                additional_tags=['0054|0016'],  # RadiopharmaceuticalInformationSequence
                prefer_mode=(
                    DICOMImageReader.PreferMode.PreferPydicomImage
                    | DICOMImageReader.PreferMode.PreferPydicomMetadata
                ),
            )

    db_path = Path('path/to/example.db')
    db = Database(db_path)
    db.create('path/to/dataset/', reader_cls=MyDICOMReader)

Database API
------------

.. automodule:: dicomselect.database
   :members:
   :undoc-members:

.. automodule:: dicomselect.readers.reader
   :members:
   :undoc-members:

.. automodule:: dicomselect.readers.dicom.reader
   :members:
   :undoc-members: