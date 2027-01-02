"""Run the tests, build a wheel, and smoke the CLI.

One command for the ship gate. Uses `uv build` when `uv` is available and
falls back to `pip wheel` with build isolation otherwise.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _run(args: list[str]) -> None:
    print("+", " ".join(args), flush=True)
    result = subprocess.run(args, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def _build_wheel(py: str, out_dir: str) -> None:
    uv = shutil.which("uv")
    if uv is not None:
        _run([uv, "build", "--wheel", "--out-dir", out_dir, str(ROOT)])
    else:
        _run([py, "-m", "pip", "wheel", "--no-deps", "-w", out_dir, str(ROOT)])


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    skip_tests = "--skip-tests" in args
    py = sys.executable
    if not skip_tests:
        _run([py, "-m", "pytest"])
    with tempfile.TemporaryDirectory() as tmp:
        _build_wheel(py, tmp)
        wheels = list(Path(tmp).glob("session_record-*.whl"))
        if len(wheels) != 1:
            print(f"expected one session_record wheel, found {len(wheels)}", file=sys.stderr)
            raise SystemExit(1)
        print(f"wheel {wheels[0].name}", flush=True)
    _run([py, "-m", "session_record", "--version"])
    _run([py, "-m", "session_record", "--help"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
