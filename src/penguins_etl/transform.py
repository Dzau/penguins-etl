"""Transform stage: clean, validate, and summarize penguin records.

The transformations, in the order ``transform`` applies them:

1. Clean text: strip spaces; write ``sex`` in lowercase.
2. Convert types: measurement text becomes numbers.
3. Reject invalid rows: a row is rejected when species, island, or
   body mass is missing, or when body mass is not a positive whole number.
4. Remove exact duplicate rows.
5. Fill a missing ``sex`` with the default value ``"unknown"``.
6. Calculate ``body_mass_kg`` from ``body_mass_g``.
7. Summarize: count penguins and average body mass by species and island.
"""

from dataclasses import dataclass

import pandas as pd

TEXT_COLUMNS = ["species", "island", "sex"]
DECIMAL_COLUMNS = ["bill_length_mm", "bill_depth_mm"]
WHOLE_NUMBER_COLUMNS = ["flipper_length_mm", "body_mass_g", "year"]

UNKNOWN_SEX = "unknown"
GRAMS_PER_KILOGRAM = 1000
REASON_COLUMN = "rejection_reason"

# Column order of the cleaned output: body_mass_kg sits next to body_mass_g.
CLEAN_COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "body_mass_kg",
    "sex",
    "year",
]
SUMMARY_COLUMNS = ["species", "island", "penguin_count", "avg_body_mass_kg"]


@dataclass
class TransformResult:
    """Everything the transform stage produces.

    Attributes:
        clean: One row per valid penguin, with typed values and body_mass_kg.
        summary: Penguin count and average body mass by species and island.
        rejected: The rejected input rows, unchanged, plus the rejection reason.
        duplicates_removed: Number of exact duplicate rows dropped.
        missing_sex_filled: Number of written rows whose sex was set to "unknown".
    """

    clean: pd.DataFrame
    summary: pd.DataFrame
    rejected: pd.DataFrame
    duplicates_removed: int
    missing_sex_filled: int


def clean_text(raw: pd.DataFrame) -> pd.DataFrame:
    """Strip spaces from the text columns and write ``sex`` in lowercase.

    A value that is empty after stripping becomes missing (NaN).
    """
    cleaned = raw.copy()
    for column in TEXT_COLUMNS:
        stripped = cleaned[column].str.strip()
        cleaned[column] = stripped.mask(stripped == "")
    cleaned["sex"] = cleaned["sex"].str.lower()
    return cleaned


def convert_types(cleaned: pd.DataFrame) -> pd.DataFrame:
    """Convert the measurement columns from text to numbers.

    Bill measurements become floats. Flipper length, body mass, and year
    become nullable integers (``Int64``). Text that is not a number, or not
    a whole number in an integer column, becomes missing (``<NA>``);
    ``find_rejections`` compares the result with the text to detect it.
    """
    typed = cleaned.copy()
    for column in DECIMAL_COLUMNS:
        typed[column] = pd.to_numeric(typed[column], errors="coerce").astype("float64")
    for column in WHOLE_NUMBER_COLUMNS:
        numbers = pd.to_numeric(typed[column], errors="coerce")
        typed[column] = numbers.where(numbers % 1 == 0).astype("Int64")
    return typed


def find_rejections(cleaned: pd.DataFrame, typed: pd.DataFrame) -> pd.Series:
    """Return the rejection reason of each row, or ``<NA>`` for a valid row.

    The rules are checked in this order, and the first match is the reason:

    - ``missing_species``, ``missing_island``: the value is blank or NA.
    - ``missing_body_mass_g``: body mass is blank or NA.
    - ``invalid_body_mass_g``: body mass is text that is not a whole number.
    - ``nonpositive_body_mass_g``: body mass is zero or negative.

    Args:
        cleaned: Output of ``clean_text`` (values still text).
        typed: Output of ``convert_types`` for the same rows.
    """
    mass_text = cleaned["body_mass_g"]
    mass = typed["body_mass_g"]
    rules = [
        ("missing_species", cleaned["species"].isna()),
        ("missing_island", cleaned["island"].isna()),
        ("missing_body_mass_g", mass_text.isna()),
        ("invalid_body_mass_g", mass_text.notna() & mass.isna()),
        ("nonpositive_body_mass_g", mass <= 0),
    ]

    reasons = pd.Series(pd.NA, index=cleaned.index, dtype="object")
    for reason, matches in rules:
        matches = matches.fillna(False).astype(bool)
        reasons = reasons.mask(reasons.isna() & matches, reason)
    return reasons


def remove_duplicates(records: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop rows that repeat an earlier row in every column.

    Returns:
        The rows without duplicates, and the number of rows dropped.
    """
    deduplicated = records.drop_duplicates(keep="first")
    return deduplicated, len(records) - len(deduplicated)


def fill_missing_sex(records: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Replace a missing ``sex`` with ``"unknown"``.

    The row is kept: sex is not needed for the body mass summary.

    Returns:
        The rows with ``sex`` filled in, and the number of values filled.
    """
    missing = records["sex"].isna()
    filled = records.assign(sex=records["sex"].fillna(UNKNOWN_SEX))
    return filled, int(missing.sum())


def add_body_mass_kg(records: pd.DataFrame) -> pd.DataFrame:
    """Add ``body_mass_kg``: body mass in grams divided by 1000."""
    kilograms = (records["body_mass_g"] / GRAMS_PER_KILOGRAM).astype("float64")
    return records.assign(body_mass_kg=kilograms)


def summarize_by_species_island(records: pd.DataFrame) -> pd.DataFrame:
    """Count penguins and average their body mass by species and island.

    Returns:
        One row per species and island, sorted by both, with the columns
        ``SUMMARY_COLUMNS``. The average is in kilograms, rounded to 3 decimals.
    """
    summary = records.groupby(["species", "island"], as_index=False).agg(
        penguin_count=("body_mass_kg", "size"),
        avg_body_mass_kg=("body_mass_kg", "mean"),
    )
    summary["penguin_count"] = summary["penguin_count"].astype("int64")
    summary["avg_body_mass_kg"] = summary["avg_body_mass_kg"].round(3)
    return summary.sort_values(["species", "island"]).reset_index(drop=True)[
        SUMMARY_COLUMNS
    ]


def transform(raw: pd.DataFrame) -> TransformResult:
    """Apply every transformation to the extracted rows.

    Args:
        raw: Output of ``extract``: one row per input record, all values text.

    Returns:
        The clean rows, the summary, the rejected rows, and counts for the
        run metrics.
    """
    cleaned = clean_text(raw)
    typed = convert_types(cleaned)

    reasons = find_rejections(cleaned, typed)
    is_rejected = reasons.notna()
    rejected = raw.loc[is_rejected].assign(**{REASON_COLUMN: reasons[is_rejected]})

    valid, duplicates_removed = remove_duplicates(typed.loc[~is_rejected])
    valid, missing_sex_filled = fill_missing_sex(valid)
    clean = add_body_mass_kg(valid)[CLEAN_COLUMNS].reset_index(drop=True)

    return TransformResult(
        clean=clean,
        summary=summarize_by_species_island(clean),
        rejected=rejected.reset_index(drop=True),
        duplicates_removed=duplicates_removed,
        missing_sex_filled=missing_sex_filled,
    )
