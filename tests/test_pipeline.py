"""Automated tests for the penguins ETL pipeline.

Most tests use tests/data/penguins_fixture.csv, 8 hand-made rows with a
known outcome:

    row  species    island     body_mass_g  sex     expected outcome
    1    Adelie     Torgersen  3750         male    kept (3.75 kg)
    2    Adelie     Torgersen  3800         female  kept (3.8 kg)
    3    Adelie     Torgersen  NA           NA      rejected: missing_body_mass_g
    4    Adelie     Dream      3900         NA      kept, sex -> "unknown"
    5    Gentoo     Biscoe     4500         female  kept
    6    Gentoo     Biscoe     4500         female  dropped: duplicate of row 5
    7    Gentoo     Biscoe     5700         male    kept
    8    Chinstrap  Dream      heavy        female  rejected: invalid_body_mass_g

So: 8 read, 2 rejected, 1 duplicate removed, 5 written, and the summary
in tests/data/expected_summary.csv.
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from penguins_etl.extract import EXPECTED_COLUMNS, extract
from penguins_etl.load import CLEAN_FILE, REJECTED_FILE, SUMMARY_FILE, load
from penguins_etl.pipeline import main, run_pipeline
from penguins_etl.transform import CLEAN_COLUMNS, SUMMARY_COLUMNS, transform

TEST_DATA = Path(__file__).parent / "data"
FIXTURE = TEST_DATA / "penguins_fixture.csv"
EXPECTED_SUMMARY = TEST_DATA / "expected_summary.csv"

PROJECT_ROOT = Path(__file__).parent.parent
SAMPLE = PROJECT_ROOT / "data" / "penguins.csv"
SAMPLE_EXPECTED = PROJECT_ROOT / "expected_output"


def write_csv(path: Path, rows: list[str]) -> Path:
    """Write a CSV with the standard header and the given data rows."""
    header = ",".join(EXPECTED_COLUMNS)
    path.write_text("\n".join([header, *rows]) + "\n")
    return path


# --- 1. Extraction ----------------------------------------------------------


def test_extract_fixture_returns_8_records_with_all_8_fields():
    raw = extract(FIXTURE)

    assert len(raw) == 8
    assert list(raw.columns) == EXPECTED_COLUMNS
    # The first record is read exactly as written in the file.
    assert raw.iloc[0].tolist() == [
        "Adelie", "Torgersen", "39.1", "18.7", "181", "3750", "male", "2007",
    ]
    # "NA" in the file is read as a missing value, not as the text "NA".
    assert pd.isna(raw.loc[2, "body_mass_g"])


def test_extract_file_without_body_mass_column_raises_clear_error(tmp_path):
    bad_file = tmp_path / "no_mass.csv"
    bad_file.write_text("species,island\nAdelie,Dream\n")

    with pytest.raises(ValueError, match="missing required column.*body_mass_g"):
        extract(bad_file)


def test_extract_missing_file_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError, match="Input file not found"):
        extract(tmp_path / "does_not_exist.csv")


# --- 2. Transformation ------------------------------------------------------


def test_transform_converts_grams_to_kilograms():
    clean = transform(extract(FIXTURE)).clean

    # Row 1: 3750 g -> 3.75 kg; numeric types, not text.
    first = clean.iloc[0]
    assert first["body_mass_g"] == 3750
    assert first["body_mass_kg"] == pytest.approx(3.75)
    assert first["bill_length_mm"] == pytest.approx(39.1)
    assert pd.api.types.is_float_dtype(clean["body_mass_kg"])
    assert list(clean.columns) == CLEAN_COLUMNS


def test_transform_summary_has_correct_count_and_average_per_group():
    summary = transform(extract(FIXTURE)).summary

    assert list(summary.columns) == SUMMARY_COLUMNS
    rows = {
        (row.species, row.island): (row.penguin_count, row.avg_body_mass_kg)
        for row in summary.itertuples()
    }
    assert rows == {
        ("Adelie", "Dream"): (1, pytest.approx(3.9)),
        ("Adelie", "Torgersen"): (2, pytest.approx(3.775)),  # (3.75 + 3.8) / 2
        ("Gentoo", "Biscoe"): (2, pytest.approx(5.1)),  # (4.5 + 5.7) / 2
    }


def test_transform_removes_exact_duplicate_row_once():
    result = transform(extract(FIXTURE))

    assert result.duplicates_removed == 1
    gentoo_4500 = result.clean[
        (result.clean["species"] == "Gentoo") & (result.clean["body_mass_g"] == 4500)
    ]
    assert len(gentoo_4500) == 1


def test_transform_strips_spaces_and_lowercases_sex(tmp_path):
    raw = extract(write_csv(tmp_path / "spaces.csv", [
        " Adelie , Dream ,40.0,18.0,190,4000, MALE ,2008",
    ]))

    clean = transform(raw).clean

    assert clean.loc[0, ["species", "island", "sex"]].tolist() == [
        "Adelie", "Dream", "male",
    ]


# --- 3. Invalid or missing data ---------------------------------------------


def test_row_with_missing_body_mass_is_rejected():
    result = transform(extract(FIXTURE))

    reasons = result.rejected["rejection_reason"]
    missing = result.rejected[reasons == "missing_body_mass_g"]
    assert len(missing) == 1
    assert missing.iloc[0]["island"] == "Torgersen"


def test_row_with_non_numeric_body_mass_is_rejected_with_original_value():
    result = transform(extract(FIXTURE))

    reasons = result.rejected["rejection_reason"]
    invalid = result.rejected[reasons == "invalid_body_mass_g"]
    assert len(invalid) == 1
    assert invalid.iloc[0]["body_mass_g"] == "heavy"  # original text is kept
    assert "Chinstrap" not in result.clean["species"].tolist()


@pytest.mark.parametrize(
    "row, reason",
    [
        ("Adelie,Dream,40.0,18.0,190,0,male,2008", "nonpositive_body_mass_g"),
        ("Adelie,Dream,40.0,18.0,190,-3500,male,2008", "nonpositive_body_mass_g"),
        ("Adelie,Dream,40.0,18.0,190,3500.5,male,2008", "invalid_body_mass_g"),
        ("Adelie,,40.0,18.0,190,3500,male,2008", "missing_island"),
        (",Dream,40.0,18.0,190,3500,male,2008", "missing_species"),
    ],
)
def test_invalid_required_value_is_rejected_with_reason(tmp_path, row, reason):
    raw = extract(write_csv(tmp_path / "one_row.csv", [row]))

    result = transform(raw)

    assert result.clean.empty
    assert result.rejected["rejection_reason"].tolist() == [reason]


def test_missing_sex_gets_default_unknown_and_row_is_kept():
    result = transform(extract(FIXTURE))

    dream = result.clean[result.clean["island"] == "Dream"]
    assert dream["sex"].tolist() == ["unknown"]
    assert result.missing_sex_filled == 1


def test_missing_optional_measurement_is_kept_as_empty(tmp_path):
    raw = extract(write_csv(tmp_path / "no_bill.csv", [
        "Gentoo,Biscoe,NA,NA,NA,5000,female,2009",
    ]))

    result = transform(raw)

    assert len(result.clean) == 1
    assert pd.isna(result.clean.loc[0, "bill_length_mm"])
    assert result.clean.loc[0, "body_mass_kg"] == pytest.approx(5.0)


# --- 4. Loading -------------------------------------------------------------


def test_load_writes_csv_files_with_expected_fields_and_values(tmp_path):
    result = transform(extract(FIXTURE))

    paths = load(result, tmp_path / "output")

    assert paths["clean"] == tmp_path / "output" / CLEAN_FILE
    assert paths["summary"] == tmp_path / "output" / SUMMARY_FILE

    clean = pd.read_csv(paths["clean"])
    assert list(clean.columns) == CLEAN_COLUMNS
    assert len(clean) == 5
    assert clean.loc[0, "body_mass_kg"] == pytest.approx(3.75)

    summary = pd.read_csv(paths["summary"])
    assert list(summary.columns) == SUMMARY_COLUMNS
    assert summary["penguin_count"].tolist() == [1, 2, 2]

    rejected = pd.read_csv(paths["rejected"])
    assert rejected["rejection_reason"].tolist() == [
        "missing_body_mass_g", "invalid_body_mass_g",
    ]


# --- 5. Complete pipeline ---------------------------------------------------


def test_complete_pipeline_on_fixture_saves_expected_summary(tmp_path):
    metrics = run_pipeline(FIXTURE, tmp_path)

    actual = pd.read_csv(tmp_path / SUMMARY_FILE)
    expected = pd.read_csv(EXPECTED_SUMMARY)
    pd.testing.assert_frame_equal(actual, expected)

    assert metrics["records_read"] == 8
    assert metrics["records_rejected"] == 2
    assert metrics["rejected_by_reason"] == {
        "invalid_body_mass_g": 1,
        "missing_body_mass_g": 1,
    }
    assert metrics["duplicates_removed"] == 1
    assert metrics["records_written"] == 5
    assert metrics["summary_rows_written"] == 3
    # Every record read is accounted for.
    assert metrics["records_read"] == (
        metrics["records_rejected"]
        + metrics["duplicates_removed"]
        + metrics["records_written"]
    )
    assert metrics["elapsed_seconds"] >= 0

    saved_metrics = json.loads((tmp_path / "run_metrics.json").read_text())
    assert saved_metrics == metrics


def test_complete_pipeline_on_sample_matches_expected_output(tmp_path):
    metrics = run_pipeline(SAMPLE, tmp_path)

    for name in (SUMMARY_FILE, CLEAN_FILE, REJECTED_FILE):
        actual = pd.read_csv(tmp_path / name)
        expected = pd.read_csv(SAMPLE_EXPECTED / name)
        pd.testing.assert_frame_equal(actual, expected, obj=name)

    assert metrics["records_read"] == 344
    assert metrics["records_rejected"] == 2
    assert metrics["records_written"] == 342
    assert metrics["summary_rows_written"] == 5


def test_command_line_returns_failing_status_for_missing_input(tmp_path, capsys):
    args = ["--input", str(tmp_path / "missing.csv"), "--output-dir", str(tmp_path)]
    status = main(args)

    assert status == 1
    assert "Input file not found" in capsys.readouterr().err
