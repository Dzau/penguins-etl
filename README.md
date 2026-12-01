# Palmer Penguins ETL pipeline

A containerized ETL pipeline for the DS2022 Data Project 1. It reads the
[Palmer Penguins](https://allisonhorst.github.io/palmerpenguins/) CSV,
cleans and validates the records, converts body mass from grams to
kilograms, and saves the **average body mass by species and island**, the
cleaned records, the rejected records, and run metrics to a directory on the
host.

- **Extract:** read `data/penguins.csv` (344 rows, 8 columns).
- **Transform:** convert types, reject invalid rows, remove duplicates, fill a
  missing `sex`, add `body_mass_kg`, and summarize.
- **Load:** write 3 CSV files and `run_metrics.json` to `output/`, which is
  mounted from the host.

One Docker container runs all three stages. The only requirement is Docker:
no Python, packages, accounts, credentials, or environment variables are
needed on the host.

## Architecture

![Architecture: the sample CSV on the host is mounted into one Docker container, where pipeline.py runs extract.py, transform.py, and load.py; the results are written to output/ on the host. Below: GitHub Actions tests the image, builds it for amd64 and arm64, and pushes it to ghcr.io, from which any Docker host, such as EC2, pulls and runs it.](assets/architecture.svg)

The dashed box is the container. `data/` and `output/` are host directories
mounted into it: the input is read-only, and the output stays on the host
after the container exits. The bottom row shows the external services used
to publish the image and to run it in the cloud. A PNG copy of the diagram is
in [`assets/architecture.png`](assets/architecture.png).

## Quick start

Requirements: [Docker](https://docs.docker.com/get-started/get-docker/) and
Git. Run every command from the repository root.

**1. Get the code**

```bash
git clone https://github.com/Dzau/penguins-etl.git
cd penguins-etl
```

**2. Build the image**

```bash
docker build -t penguins-etl:1.0.1 .
```

**3. Run the complete pipeline on the sample data (one command)**

On macOS or Linux (bash or zsh):

```bash
mkdir -p output
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/data:/app/data:ro" -v "$PWD/output:/app/output" penguins-etl:1.0.1
```

- `-v "$PWD/data:/app/data:ro"` mounts the sample input read-only.
- `-v "$PWD/output:/app/output"` mounts `output/`, so the results stay on your
  computer after the container exits.
- `--user "$(id -u):$(id -g)"` runs the container with your own user ID, so it
  can write to `output/` on any Linux computer, and the files belong to you.
- `mkdir -p output` comes first: if Docker creates the directory, on Linux it
  belongs to root.

On Windows PowerShell, write `${PWD}` and leave out `--user` (`id` does not
exist there, and Docker Desktop handles file ownership):

```powershell
mkdir output -Force
docker run --rm -v "${PWD}/data:/app/data:ro" -v "${PWD}/output:/app/output" penguins-etl:1.0.1
```

**4. Run the automated tests inside the container**

```bash
docker run --rm penguins-etl:1.0.1 pytest -v
```

The output ends with `20 passed`. pytest returns exit status 0 when every
test passes and 1 when any test fails (`echo $?` shows it).

### Run without a build: GitHub Container Registry

The image is published on `ghcr.io` for `linux/amd64` and `linux/arm64`, so
this works on Intel/AMD and Apple-chip computers, and on EC2. The sample data
is inside the image, so only the output directory is mounted:

```bash
mkdir -p output
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output:/app/output" ghcr.io/dzau/penguins-etl:1.0.1
```

The tests run the same way:

```bash
docker run --rm ghcr.io/dzau/penguins-etl:1.0.1 pytest -v
```

The image is built, tested, and pushed by the GitHub Actions workflow
[`.github/workflows/publish.yml`](.github/workflows/publish.yml) when a version
tag like `v1.0.1` is pushed. Version `1.0.0` is still available; `1.0.1`
adds the `--user` option to the documented commands and fixes code style, and
gives identical results.

### Run on your own file

The pipeline takes two options. Use the image name, followed by the complete
command:

```bash
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/my_data:/app/data:ro" -v "$PWD/output:/app/output" \
  penguins-etl:1.0.1 python -m penguins_etl.pipeline --input data/my_penguins.csv --output-dir output
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--input` | `data/penguins.csv` | CSV file with the 8 palmerpenguins columns |
| `--output-dir` | `output` | directory for the results; created if missing |

The file must have the columns `species`, `island`, `bill_length_mm`,
`bill_depth_mm`, `flipper_length_mm`, `body_mass_g`, `sex`, `year`; otherwise
the pipeline stops with a clear error and exit status 1.

**Configuration:** none. The pipeline uses no environment variables,
credentials, or network access, so there is no `.env.example`.

## Data source

| | |
| --- | --- |
| Dataset | Palmer Penguins, from the `palmerpenguins` package |
| File | [`penguins.csv`](https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/inst/extdata/penguins.csv), saved as [`data/penguins.csv`](data/penguins.csv) on 2026-12-01 |
| SHA-256 | `f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93` |
| Size | 344 rows, 8 columns; missing values are written `NA` |
| License | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) (public domain) |

The columns are `species` (Adelie, Chinstrap, Gentoo), `island` (Biscoe, Dream,
Torgersen), `bill_length_mm`, `bill_depth_mm`, `flipper_length_mm`,
`body_mass_g`, `sex`, and `year` (2007–2009). The data has real gaps: 2 rows
have no measurements at all, and 11 rows have no `sex`.

## What the pipeline does

| Stage | Function | What it does |
| --- | --- | --- |
| Extract | `extract()` | Reads the CSV with every value as text, turns `NA` and blank cells into missing values, and checks that all 8 columns exist. |
| Transform | `clean_text()` | Strips spaces from `species`, `island`, `sex`; writes `sex` in lowercase. |
| | `convert_types()` | Converts the measurement columns from text to numbers: bill measurements to floats, flipper length, body mass, and year to integers. |
| | `find_rejections()` | Rejects a row when `species`, `island`, or `body_mass_g` is missing, when `body_mass_g` is not a whole number (`heavy`, `3500.5`), or when it is 0 or negative. Each rejected row keeps its original values and gets a `rejection_reason`. |
| | `remove_duplicates()` | Drops rows that repeat an earlier row in every column. |
| | `fill_missing_sex()` | Sets a missing `sex` to the default `unknown`; the row is kept because `sex` is not needed for the summary. Missing bill or flipper measurements stay empty. |
| | `add_body_mass_kg()` | Calculates `body_mass_kg = body_mass_g / 1000`. |
| | `summarize_by_species_island()` | Counts penguins and averages `body_mass_kg` (3 decimals) by species and island. |
| Load | `load()`, `write_metrics()` | Writes the three tables as CSV and the run metrics as JSON to the output directory. |

`pipeline.py` runs the stages in order (`run_pipeline()`), measures the
elapsed time, and prints the summary and the run metrics. The code is in
[`src/penguins_etl/`](src/penguins_etl/).

## Output

The results are written to **`output/`** in the repository root on the host
(`/app/output` in the container). A run replaces the files of the previous run.

| File | Content |
| --- | --- |
| `mass_by_species_island.csv` | The summary: 5 rows, one per species and island |
| `penguins_clean.csv` | The 342 valid records, typed, with `body_mass_kg` |
| `rejected_rows.csv` | The 2 rejected records with their `rejection_reason` |
| `run_metrics.json` | The run metrics (below) |

The output of the sample run is committed in
[`expected_output/`](expected_output/). The summary,
`mass_by_species_island.csv`:

| species | island | penguin_count | avg_body_mass_kg |
| --- | --- | ---: | ---: |
| Adelie | Biscoe | 44 | 3.71 |
| Adelie | Dream | 56 | 3.688 |
| Adelie | Torgersen | 51 | 3.706 |
| Chinstrap | Dream | 68 | 3.733 |
| Gentoo | Biscoe | 123 | 5.076 |

### Run metrics

Every run prints these metrics and saves them in `output/run_metrics.json`:

```text
extract:   read 344 records from data/penguins.csv
transform: kept 342, rejected 2, removed 0 duplicates
load:      wrote 4 files to output

Average body mass by species and island
  species    island  penguin_count  avg_body_mass_kg
   Adelie    Biscoe             44             3.710
   Adelie     Dream             56             3.688
   Adelie Torgersen             51             3.706
Chinstrap     Dream             68             3.733
   Gentoo    Biscoe            123             5.076

Run metrics
  records read           344   data/penguins.csv
  records rejected         2   missing_body_mass_g: 2
  duplicates removed       0
  missing sex filled       9
  records written        342   output/penguins_clean.csv
  summary rows             5   output/mass_by_species_island.csv
  elapsed time         0.013 s
  metrics file                 output/run_metrics.json
```

Every record read is accounted for: `records_read = records_rejected +
duplicates_removed + records_written` (344 = 2 + 0 + 342). The JSON file
also has the start time (UTC), the rejection count for each reason, and the
paths of the output files. `started_at_utc` and `elapsed_seconds` differ on
every run; the other values are the same.

## Tests

[`tests/test_pipeline.py`](tests/test_pipeline.py) has 16 test functions (20
test cases with the parametrized one). Most use
[`tests/data/penguins_fixture.csv`](tests/data/penguins_fixture.csv), 8
hand-made rows with a known result: 1 row with missing body mass, 1 with the
text `heavy` as body mass, 1 exact duplicate, and 1 with missing `sex`. The
expected summary is
[`tests/data/expected_summary.csv`](tests/data/expected_summary.csv).

| Required case | Tests | Input → expected result |
| --- | --- | --- |
| Extraction | `test_extract_fixture_returns_8_records_with_all_8_fields`, `test_extract_file_without_body_mass_column_raises_clear_error`, `test_extract_missing_file_raises_file_not_found` | fixture → 8 records, the 8 columns, first row's exact values, `NA` read as missing; a file without `body_mass_g` → `ValueError` naming the column |
| Transformation | `test_transform_converts_grams_to_kilograms`, `test_transform_summary_has_correct_count_and_average_per_group`, `test_transform_removes_exact_duplicate_row_once`, `test_transform_strips_spaces_and_lowercases_sex` | 3750 g → 3.75 kg; Adelie/Torgersen → 2 penguins, (3.75 + 3.8) / 2 = 3.775 kg; the duplicate Gentoo row is kept once; `" MALE "` → `male` |
| Invalid or missing data | `test_row_with_missing_body_mass_is_rejected`, `test_row_with_non_numeric_body_mass_is_rejected_with_original_value`, `test_invalid_required_value_is_rejected_with_reason` (5 cases), `test_missing_sex_gets_default_unknown_and_row_is_kept`, `test_missing_optional_measurement_is_kept_as_empty` | `NA` mass → rejected `missing_body_mass_g`; `heavy` → rejected `invalid_body_mass_g` with `heavy` kept; 0, −3500 → `nonpositive_body_mass_g`; 3500.5 → `invalid_body_mass_g`; blank island or species → rejected; missing sex → `unknown`; missing bill length → row kept, value empty |
| Loading | `test_load_writes_csv_files_with_expected_fields_and_values` | the 3 CSV files have the expected columns, 5 clean rows, 3.75 kg in row 1, counts 1, 2, 2, and the 2 rejection reasons |
| Complete pipeline | `test_complete_pipeline_on_fixture_saves_expected_summary`, `test_complete_pipeline_on_sample_matches_expected_output`, `test_command_line_returns_failing_status_for_missing_input` | fixture → summary equals `expected_summary.csv`, metrics 8 read / 2 rejected / 1 duplicate / 5 written; the full sample → every CSV equals `expected_output/`; a missing input file → exit status 1 |

Run them in the container (no local install):

```bash
docker run --rm penguins-etl:1.0.1 pytest -v
```

Or on the host with [uv](https://docs.astral.sh/uv/), if you have it:

```bash
uv run pytest -v
```

### Code style

The code follows PEP 8, checked by [ruff](https://docs.astral.sh/ruff/) with
the settings in `pyproject.toml`: line length 88, pycodestyle errors and
warnings, pyflakes, and import order. GitHub Actions runs the check on every
push; on your computer, if you have uv:

```bash
uvx ruff@0.17.6 check
```

## Cloud run on AWS EC2

The image from `ghcr.io` runs unchanged on an EC2 instance, with no build and
no clone. The scripts in [`ec2/`](ec2/) follow DS2022 Class 09:

1. Start the Learner Lab and update `~/.aws/credentials`.
2. `bash ec2/launch.sh` starts an Ubuntu `t3.micro` instance (amd64) whose
   user data ([`ec2/user_data.sh`](ec2/user_data.sh)) installs Docker, and
   prints the next commands.
3. [`ec2/run_on_ec2.sh`](ec2/run_on_ec2.sh) runs on the instance over `ssh`:
   it prints the instance metadata, runs
   `docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output:/app/output" ghcr.io/dzau/penguins-etl:1.0.1`,
   lists and prints the saved files, and runs the tests.
4. `scp` copies `output/` back, then the instance is terminated.

### Evidence of the run (2026-12-01)

The run used instance `i-063ba73466e1c4583`, a `t3.micro` (x86_64) in
`us-east-1a`. It pulled the image from `ghcr.io` (no build), ran the
pipeline, saved the four files to the mounted `output/` directory, and passed
all 20 tests. The instance was then terminated.

The run used version `1.0.0`, before `--user` was added to the documented
commands. It did not need it: the `ubuntu` user on the instance has user ID
1000, the same as the image's user `app`. Version `1.0.1` gives identical
results.

- Full session log: [`assets/ec2-run.txt`](assets/ec2-run.txt)
- Saved output, copied back with `scp`:
  [`assets/ec2-output/`](assets/ec2-output/). The three CSV files are
  byte-identical to [`expected_output/`](expected_output/); only the time
  fields in `run_metrics.json` differ.

Excerpt of the log (the layer-by-layer pull progress is left out):

```text
== Which machine is this? (EC2 instance metadata, IMDSv2)
instance-id                i-063ba73466e1c4583
instance-type              t3.micro
placement/availability-zone us-east-1a
architecture               x86_64
date (UTC)                 2026-12-01 19:41:51

$ docker run --rm -v "$PWD/output:/app/output" ghcr.io/dzau/penguins-etl:1.0.0
Unable to find image 'ghcr.io/dzau/penguins-etl:1.0.0' locally
1.0.0: Pulling from dzau/penguins-etl
...
Digest: sha256:dd844d557db1b8f7fd6be0f5f75a84d773af626a341010a7efbc156c97c65a55
Status: Downloaded newer image for ghcr.io/dzau/penguins-etl:1.0.0
extract:   read 344 records from data/penguins.csv
transform: kept 342, rejected 2, removed 0 duplicates
load:      wrote 4 files to output
...
Run metrics
  records read           344   data/penguins.csv
  records rejected         2   missing_body_mass_g: 2
  duplicates removed       0
  missing sex filled       9
  records written        342   output/penguins_clean.csv
  summary rows             5   output/mass_by_species_island.csv
  elapsed time         0.034 s
  metrics file                 output/run_metrics.json

$ ls -l output
-rw-r--r-- 1 ubuntu ubuntu   165 Dec  1 19:42 mass_by_species_island.csv
-rw-r--r-- 1 ubuntu ubuntu 16989 Dec  1 19:42 penguins_clean.csv
-rw-r--r-- 1 ubuntu ubuntu   191 Dec  1 19:42 rejected_rows.csv
-rw-r--r-- 1 ubuntu ubuntu   539 Dec  1 19:42 run_metrics.json

$ docker run --rm ghcr.io/dzau/penguins-etl:1.0.0 pytest -q
....................                                                     [100%]
20 passed in 2.25s
```

## Repository layout

```text
penguins-etl/
├── Dockerfile                  # python:3.13-slim + uv, non-root user, CMD runs the pipeline
├── .dockerignore
├── pyproject.toml, uv.lock     # dependencies: pandas; dev group: pytest; ruff settings
├── src/penguins_etl/
│   ├── extract.py              # Extract stage
│   ├── transform.py            # Transform stage
│   ├── load.py                 # Load stage
│   └── pipeline.py             # runs E -> T -> L, metrics, command line
├── data/penguins.csv           # fixed sample input (344 rows)
├── expected_output/            # output of the sample run
├── tests/
│   ├── test_pipeline.py        # 16 test functions, 20 test cases
│   └── data/                   # 8-row fixture and its expected summary
├── assets/                     # architecture diagram (SVG, PNG), EC2 run log and output
├── ec2/                        # launch an EC2 instance and run the image there
├── .github/workflows/publish.yml   # lint, test, build amd64 + arm64, push to ghcr.io
└── LICENSE
```

## Troubleshooting

- **`Permission denied` writing to `output` (Linux).** Without `--user`, the
  container runs as its own user `app` (user ID 1000), which may not write to
  a directory that belongs to another user ID. Keep
  `--user "$(id -u):$(id -g)"` in the command, and create `output/` before
  the run (`mkdir -p output`): if Docker creates it, it belongs to root.
- **`exec format error`.** The image was built for another CPU type, such as
  an image built on an Apple-chip Mac and then run on an Intel/AMD machine. Use the
  `ghcr.io` image, which has both, or build on the machine that runs it.
- **Windows PowerShell.** Use the PowerShell command in step 3: `${PWD}`
  instead of `$PWD`, and no `--user`.
- **`Input file not found`.** The `-v` for `data/` points to the wrong
  directory: run the command from the repository root.

## Credits

- **Data:** Horst AM, Hill AP, Gorman KB (2020). *palmerpenguins: Palmer
  Archipelago (Antarctica) penguin data.* R package version 0.1.0.
  <https://allisonhorst.github.io/palmerpenguins/>.
  doi:[10.5281/zenodo.3960218](https://doi.org/10.5281/zenodo.3960218). CC0 1.0.
- **Original study:** Gorman KB, Williams TD, Fraser WR (2014). Ecological
  sexual dimorphism and environmental variability within a community of
  Antarctic penguins (genus *Pygoscelis*). *PLoS ONE* 9(3): e90081.
  <https://doi.org/10.1371/journal.pone.0090081>. Data collected by Dr. Kristen
  Gorman with the [Palmer Station Antarctica LTER](https://pallter.marine.rutgers.edu/).
- **Course material:** the `Dockerfile` follows the pattern of DS2022 Lab 09
  and [Class 09: Containers](https://github.com/ksiller/DS2022/blob/main/class/09-containers/README.md).
- **Software:** [pandas](https://pandas.pydata.org/),
  [pytest](https://docs.pytest.org/), [uv](https://docs.astral.sh/uv/),
  [Docker](https://www.docker.com/), and the
  [Docker GitHub Actions](https://github.com/docker/build-push-action).
- Developed with the help of Claude Code (Anthropic).

## License

The code is released under the [MIT License](LICENSE). The sample data is
CC0 1.0; see Credits.
