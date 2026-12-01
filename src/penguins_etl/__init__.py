"""ETL pipeline for the Palmer Penguins dataset.

Stages:
    extract   -- read the raw CSV (extract.py)
    transform -- clean, validate, and summarize the records (transform.py)
    load      -- write the results to an output directory (load.py)

pipeline.py runs the three stages in order and records run metrics.
"""

__version__ = "1.0.1"
