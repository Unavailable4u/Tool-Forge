"""Run the S01 checks and write S01-results.csv. Run from the repository root with the venv active: python check_S01.py"""

import csv
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PATCH = "S01"
ROOT = Path.cwd()
PY = sys.executable
RUFF = [shutil.which("ruff")] if shutil.which("ruff") else [PY, "-m", "ruff"]
# Tests that fail on the maintainer's Windows machine for reasons that are not the patch's (Linux-only sandbox, shell converter).
KNOWN_WINDOWS = {
    "test_site_plots.py::test_the_attack_containment_figures_are_the_benchmarks",
    "test_site_plots.py::test_every_plot_has_a_title_a_description_and_every_row_with_n",
    "test_site_plots.py::test_a_plot_prints_no_number_its_table_does_not",
    "test_site_plots.py::test_plots_need_no_script_and_load_nothing",
    "test_site_data.py::test_a_challenger_result_is_read_into_the_documented_shape",
    "test_site_data.py::test_with_results_every_figure_comes_from_results_json",
    "test_site_build.py::test_with_a_converter_the_page_gets_a_share_image",
}


def files(*patterns):
    return sorted(p.relative_to(ROOT).as_posix() for pattern in patterns for p in ROOT.glob(pattern))


# (step name, "pytest" or "cmd", arguments). No wildcards here: `files()` expands them.
# REPLACE these steps with the checks of your patch (its Run section, plus the two ruff steps).
STEPS = [
    ("schema tests", "pytest", ["tests/test_stage_schema.py"]),
    (
        "site group",
        "pytest",
        files("tests/test_site_*.py", "tests/test_tour_*.py", "tests/test_stage_*.py")
        + ["tests/test_repo_hygiene.py", "tests/test_hygiene_audit.py"],
    ),
    ("docs scan", "pytest", ["tests/test_g5_prompt.py"]),
    ("ruff check", "cmd", [*RUFF, "check", ".", "--extend-exclude", "check_S01.py"]),
    ("ruff format", "cmd", [*RUFF, "format", "--check", ".", "--extend-exclude", "check_S01.py"]),
]


def one_line(text, limit=400):
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


def run(argv, timeout=1800):
    start = time.time()
    try:
        done = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=timeout)
        return done.returncode, (done.stdout or "") + (done.stderr or ""), time.time() - start
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc), time.time() - start


def git(*args):
    code, out, _ = run(["git", *args], timeout=60)
    return out.strip() if code == 0 else "unavailable"


def pytest_rows(step, args):
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "junit.xml"
        code, out, seconds = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", *args])
        rows = []
        if report.is_file():
            for case in ET.parse(report).getroot().iter("testcase"):
                outcome, detail = "passed", ""
                for child in case:
                    if child.tag in {"failure", "error", "skipped"}:
                        outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[child.tag]
                        detail = one_line(child.get("message") or child.text)
                        break
                name = case.get("classname", "").split(".")[-1] + ".py::" + case.get("name", "")
                rows.append([PATCH, step, name, outcome, case.get("time", ""), name in KNOWN_WINDOWS, detail])
        else:
            rows.append([PATCH, step, "(pytest produced no report)", "error", f"{seconds:.1f}", "", one_line(out, 800)])
        return rows, code, seconds


def main():
    rows = [
        [PATCH, "env", f"python {platform.python_version()} on {platform.platform()}", "info", "", "", ""],
        [PATCH, "env", f"git {git('rev-parse', '--short', 'HEAD')}", "info", "", "", f"{len(git('status', '--short').splitlines())} changed paths"],
    ]
    for step, kind, args in STEPS:
        if kind == "pytest":
            found, code, seconds = pytest_rows(step, args)
            rows += found
        else:
            code, out, seconds = run(args)
            tail = " | ".join(line for line in out.splitlines()[-8:] if line.strip())
            rows.append([PATCH, step, " ".join(Path(args[0]).stem.split() + args[1:]).replace("-m ruff ", "ruff "), "passed" if code == 0 else "failed", f"{seconds:.1f}", "", one_line(tail, 1500)])
        rows.append([PATCH, step, "(step)", "passed" if code == 0 else "exit " + str(code), f"{seconds:.1f}", "", ""])
    target = ROOT / f"{PATCH}-results.csv"
    with target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["patch", "step", "test", "outcome", "seconds", "known_windows", "detail"])
        writer.writerows(rows)
    counts = {}
    for row in rows:
        if row[3] != "info" and row[2] != "(step)":
            counts[row[3]] = counts.get(row[3], 0) + 1
    print(f"wrote {target}  {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
