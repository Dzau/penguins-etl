# 1. Official Python image, same version as .python-version, small "slim" variant
FROM python:3.13-slim

# 2. Standard OCI labels; "source" links the ghcr.io package to the repository
LABEL org.opencontainers.image.title="penguins-etl" \
      org.opencontainers.image.description="Data Project 1: containerized ETL pipeline for the Palmer Penguins dataset" \
      org.opencontainers.image.source="https://github.com/Dzau/penguins-etl" \
      org.opencontainers.image.licenses="MIT"

# 3. The uv program, in a fixed version, copied from the official uv image
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /bin/uv

# 4. An ordinary (non-root) user to run the container
RUN useradd --create-home app

# 5. Working directory for everything below
WORKDIR /app

# 6. Only the dependency files first, so code changes don't reinstall packages
COPY pyproject.toml uv.lock ./

# 7. Install exactly the locked packages into /app/.venv, including the dev
#    group (pytest) so the tests can run inside the container
RUN uv sync --frozen --no-install-project --no-cache

# 8. The code, the tests, the sample input, and the expected output
COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/
COPY expected_output/ ./expected_output/

# 9. The output directory; a host directory is mounted over it at run time
RUN mkdir /app/output && chown app:app /app/output

# 10. Use the venv's python first, and let Python find the penguins_etl package
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 11. Run as the ordinary user, not root. The documented run command replaces
#     it with your own user ID (--user "$(id -u):$(id -g)"), so the container
#     can write to the mounted output/ directory on any Linux host.
USER app

# 12. Default command: the complete pipeline on data/penguins.csv -> output/.
#     Another command after the image name replaces it, e.g. "pytest -v".
CMD ["python", "-m", "penguins_etl.pipeline", "--input", "data/penguins.csv", "--output-dir", "output"]
