# Contributing to session-record

Contributions are welcome via pull requests against `main`.

## Development Setup

Requires Python 3.11 or newer and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --frozen --all-extras
```

Alternatively, with a standard virtual environment:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
```

## Running Tests, Linting, and Verification

Run the linter, strict-warning test suite (90% minimum coverage gate), and package smoke check before opening a pull request:

```bash
uv run --frozen ruff check
uv run --frozen pytest -W error
uv run --frozen pip-audit --skip-editable
python verify.py
```

### Fuzzing

`fuzz/fuzz_session_record.py` provides an [Atheris](https://github.com/google/atheris) fuzzing harness covering Grok JSONL transcript ingestion, address parsing, CLI flag parsing, and `RecordStore` validation. Deterministic seed corpus regression tests run on every platform under `pytest`:

```bash
uv run --frozen pytest -W error tests/test_fuzz_corpus.py
```

On Linux with `atheris` installed, run continuous coverage-guided fuzzing directly:

```bash
python fuzz/fuzz_session_record.py -atheris_runs=50000
```

### Architecture Map

If you add, move, or remove files or directories, update `atlas/boundaries.yaml` if needed and regenerate the Atlas map:

```bash
npx --yes @dogfood-lab/atlas@1.28.0 map
npx --yes @dogfood-lab/atlas@1.28.0 check
```

## Pull Request Workflow

1. Create a feature or fix branch from `main`.
2. Add or update unit tests in `tests/` so total and patch coverage remain at or above 90%.
3. Ensure `ruff check`, `pytest -W error`, `pip-audit`, and `atlas check` pass with zero warnings or errors.
4. Open a pull request against `main` describing the change and verification steps.

## Security Reports

Do not report security vulnerabilities in public issues or pull requests. Follow [SECURITY.md](SECURITY.md) to open a private security advisory.
