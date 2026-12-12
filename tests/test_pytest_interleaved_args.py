"""The installed pytest keeps a subdirectory conftest's fixtures when the
command line leaves that directory and comes back (LLM-COP-91).

A lane runs its selected tests as one `pytest -x <files>` call, in an order
that can put a non-browser file between two tests/browser/ files. pytest 9.1.x
registers a conftest's fixtures on the first `Dir` node collected for its path
only, so the second visit to tests/browser/ built a fresh node with none of
them and every test there failed with "fixture 'page' not found". 9.2.0 fixed
it, and requirements-dev.txt pins that. Bare `pytest`, as CI runs it, walks
each directory once and never saw this, so this test is what notices a pin
moved back onto an affected release.

It builds a throwaway tree in tmp_path and runs pytest on it in a subprocess,
so it needs no Chrome and fails on the installed pytest, never on app code.
"""

import subprocess
import sys

CONFTEST = """\
import pytest


@pytest.fixture
def subdir_fixture():
    return "from tests/browser/conftest.py"
"""

USES_FIXTURE = """\
def test_uses_subdir_fixture(subdir_fixture):
    assert subdir_fixture == "from tests/browser/conftest.py"
"""


def test_subdirectory_conftest_fixture_survives_interleaved_args(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    browser = tmp_path / "tests" / "browser"
    browser.mkdir(parents=True)
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    pass\n")
    (browser / "conftest.py").write_text(CONFTEST)
    (browser / "test_b.py").write_text(USES_FIXTURE)
    (browser / "test_v.py").write_text(USES_FIXTURE)

    run = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "tests/browser/test_b.py", "tests/test_a.py", "tests/browser/test_v.py",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
        timeout=120,
    )

    output = run.stdout + run.stderr
    assert run.returncode == 0, (
        "pytest lost tests/browser/conftest.py's fixture when the arguments "
        "returned to tests/browser/ after a file outside it. pytest 9.1.x has "
        "this defect; requirements-dev.txt must pin a release without it "
        f"(9.2.0 or later).\n{output}"
    )
    assert "3 passed" in output, output
