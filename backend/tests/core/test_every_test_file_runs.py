"""pytest silently skips a test file without a test function, and GitHub runs only what ci.yml names."""

import re
from pathlib import Path

import yaml

TESTS = Path(__file__).resolve().parents[1]
WORKFLOW = TESTS.parents[1] / ".github" / "workflows" / "ci.yml"


def test_every_test_file_has_a_test():
    files = TESTS.rglob("test_*.py")
    without = [str(f.relative_to(TESTS)) for f in files if not re.search(r"^\s*def test_", f.read_text("utf-8"), re.M)]
    assert without == []


def test_github_runs_the_website_and_database_tests():
    jobs = yaml.safe_load(WORKFLOW.read_text("utf-8"))["jobs"]

    website = jobs["frontend-ci"]["steps"]
    assert any(step.get("run") == "npm test" for step in website)
    # The test command needs Node 22
    versions = [step["with"]["node-version"] for step in website if "setup-node" in step.get("uses", "")]
    assert versions == [22]

    backend = next(step for step in jobs["backend-ci"]["steps"] if "pytest" in step.get("run", ""))
    assert backend["env"]["TEST_DATABASE_URL"].endswith("/oncovision_test")
