"""Run the complete pipeline: extract -> transform -> load, with run metrics.

Usage (inside the container, the defaults need no arguments):

    python -m penguins_etl.pipeline [--input CSV] [--output-dir DIR]
"""

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from penguins_etl.extract import extract
from penguins_etl.load import METRICS_FILE, load, write_metrics
from penguins_etl.transform import REASON_COLUMN, TransformResult, transform

DEFAULT_INPUT = Path("data/penguins.csv")
DEFAULT_OUTPUT_DIR = Path("output")

log = logging.getLogger("penguins_etl")


def build_metrics(
    input_path: Path,
    records_read: int,
    result: TransformResult,
    output_paths: dict[str, Path],
    started_at: datetime,
    elapsed_seconds: float,
) -> dict:
    """Collect the run metrics in a JSON-ready dictionary.

    Every record read is either rejected, dropped as a duplicate, or
    written, so ``records_read`` equals the sum of those three counts.
    """
    reason_counts = result.rejected[REASON_COLUMN].value_counts().sort_index()
    return {
        "input_file": str(input_path),
        "started_at_utc": started_at.isoformat(timespec="seconds"),
        "elapsed_seconds": round(elapsed_seconds, 4),
        "records_read": records_read,
        "records_rejected": len(result.rejected),
        "rejected_by_reason": {str(k): int(v) for k, v in reason_counts.items()},
        "duplicates_removed": result.duplicates_removed,
        "missing_sex_filled": result.missing_sex_filled,
        "records_written": len(result.clean),
        "summary_rows_written": len(result.summary),
        "output_files": {name: str(path) for name, path in output_paths.items()},
    }


def run_pipeline(input_path: str | Path, output_dir: str | Path) -> dict:
    """Extract, transform, and load one input file; save and return metrics.

    Args:
        input_path: The penguins CSV to read.
        output_dir: Directory for the output files and ``run_metrics.json``.

    Returns:
        The run metrics (see ``build_metrics``).
    """
    input_path, output_dir = Path(input_path), Path(output_dir)
    started_at = datetime.now(timezone.utc)
    start = time.perf_counter()

    raw = extract(input_path)
    log.info("extract:   read %d records from %s", len(raw), input_path)

    result = transform(raw)
    log.info(
        "transform: kept %d, rejected %d, removed %d duplicates",
        len(result.clean),
        len(result.rejected),
        result.duplicates_removed,
    )

    output_paths = load(result, output_dir)
    output_paths["metrics"] = output_dir / METRICS_FILE
    log.info("load:      wrote %d files to %s", len(output_paths), output_dir)

    metrics = build_metrics(
        input_path,
        len(raw),
        result,
        output_paths,
        started_at,
        time.perf_counter() - start,
    )
    write_metrics(metrics, output_dir)
    return metrics


def format_report(metrics: dict) -> str:
    """Return the run metrics as a short, aligned text report."""
    reasons = ", ".join(f"{k}: {v}" for k, v in metrics["rejected_by_reason"].items())
    files = metrics["output_files"]
    lines = [
        "Run metrics",
        f"  records read        {metrics['records_read']:>6}   {metrics['input_file']}",
        f"  records rejected    {metrics['records_rejected']:>6}   {reasons or '-'}",
        f"  duplicates removed  {metrics['duplicates_removed']:>6}",
        f"  missing sex filled  {metrics['missing_sex_filled']:>6}",
        f"  records written     {metrics['records_written']:>6}   {files['clean']}",
        f"  summary rows        {metrics['summary_rows_written']:>6}   {files['summary']}",
        f"  elapsed time        {metrics['elapsed_seconds']:>6.3f} s",
        f"  metrics file                 {files['metrics']}",
    ]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="python -m penguins_etl.pipeline",
        description="ETL pipeline: average penguin body mass by species and island.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help=f"penguins CSV to read (default: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"directory for the results (default: {DEFAULT_OUTPUT_DIR})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline from the command line. Returns the exit status."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    args = parse_args(argv)

    try:
        metrics = run_pipeline(args.input, args.output_dir)
    except (FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except PermissionError as error:
        print(
            f"error: {error}\nCreate the output directory on the host before "
            "the run (mkdir -p output), so that the container can write to it.",
            file=sys.stderr,
        )
        return 1

    summary = pd.read_csv(metrics["output_files"]["summary"])
    print("\nAverage body mass by species and island")
    print(summary.to_string(index=False))
    print()
    print(format_report(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
