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

Database API
------------

.. automodule:: dicomselect.database
   :members:
   :undoc-members:

.. automodule:: dicomselect.reader
   :members:
   :undoc-members: