"""Extract stage: read the raw Palmer Penguins CSV file."""

from pathlib import Path

import pandas as pd

# Columns of the palmerpenguins CSV, in their original order.
EXPECTED_COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
]

# Text that marks a missing value. The source file writes "NA".
MISSING_MARKERS = ["", "NA", "NaN", "null"]


def extract(path: str | Path) -> pd.DataFrame:
    """Read the penguins CSV at ``path`` and return its rows.

    Every value is read as text. The transform stage, not the CSV parser,
    decides which values are valid numbers, so it can count and reject
    invalid values instead of losing them silently. Missing markers
    (``NA`` or an empty cell) become ``NaN``.

    Args:
        path: Location of the CSV file.

    Returns:
        A DataFrame with exactly the columns in ``EXPECTED_COLUMNS``.

    Raises:
        FileNotFoundError: If ``path`` is not a file.
        ValueError: If a required column is missing from the file.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    raw = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        na_values=MISSING_MARKERS,
    )

    missing = [column for column in EXPECTED_COLUMNS if column not in raw.columns]
    if missing:
        raise ValueError(
            f"{path} is missing required column(s): {', '.join(missing)}"
        )

    return raw[EXPECTED_COLUMNS].copy()
