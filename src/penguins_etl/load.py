"""Load stage: write the transformed data to an output directory."""

import json
from pathlib import Path

from penguins_etl.transform import TransformResult

CLEAN_FILE = "penguins_clean.csv"
SUMMARY_FILE = "mass_by_species_island.csv"
REJECTED_FILE = "rejected_rows.csv"
METRICS_FILE = "run_metrics.json"


def load(result: TransformResult, output_dir: str | Path) -> dict[str, Path]:
    """Write the clean rows, the summary, and the rejected rows as CSV files.

    In the container, ``output_dir`` is a directory mounted from the host,
    so the files stay on the host after the container exits. Existing files
    with the same names are replaced.

    Args:
        result: Output of ``transform``.
        output_dir: Directory for the files; it is created if missing.

    Returns:
        The path of each file written, keyed by "clean", "summary", "rejected".
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "clean": output_dir / CLEAN_FILE,
        "summary": output_dir / SUMMARY_FILE,
        "rejected": output_dir / REJECTED_FILE,
    }
    result.clean.to_csv(paths["clean"], index=False)
    result.summary.to_csv(paths["summary"], index=False)
    result.rejected.to_csv(paths["rejected"], index=False)
    return paths


def write_metrics(metrics: dict, output_dir: str | Path) -> Path:
    """Write the run metrics as JSON to ``output_dir/run_metrics.json``."""
    path = Path(output_dir) / METRICS_FILE
    path.write_text(json.dumps(metrics, indent=2) + "\n")
    return path
