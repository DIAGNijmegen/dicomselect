Converting your data
--------------------------

See :doc:`query` on how to create a query used to plan out a conversion.

.. code-block:: python

    plan = db.plan('{patient_id}/prostateX_{series_description}_{instance_creation_time}', query_0000)

    # ensure these properties are set
    plan.target_dir = 'path/to/output_directory'
    plan.extension = '.mha'

    # print out a detailed structure of our intended conversion
    print(plan)

    plan.execute(max_workers=4)

    # optionally pass a custom reader, independently of the one used during database creation
    # plan.execute(max_workers=4, reader_cls=MyDICOMReader)

The `print` gives:

.. code-block:: console

    dicomselect conversion plan

    source_dir          C:\Repos\dicomselect\tests\input\ProstateX
    target_dir          C:\Repos\dicomselect\tests\output\example
    extension           .mha

    .
    └── ProstateX-0000
        ├── prostateX_ep2d_diff_tra_DYNDISTCALC_BVAL_120403.703.mha
        ├── prostateX_ep2d_diff_tra_DYNDIST_120403.515.mha
        ├── prostateX_ep2d_diff_tra_DYNDIST_ADC_120403.625.mha
        ├── prostateX_t2_tse_tra_115754.609.mha
        └── prostateX_tfl_3d PD ref_tra_1.5x1.5_t3_120615.109.mha

Conversion API
--------------

.. automodule:: dicomselect.convert
   :members:
   :undoc-members: