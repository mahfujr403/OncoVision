"""The README files and `.env.example` name the values that the code really uses."""

import json
import re
from pathlib import Path

import pytest

from app.core.settings import Settings

BACKEND = Path(__file__).resolve().parents[2]
PROJECT = BACKEND.parent
README = (BACKEND / "README.md").read_text(encoding="utf-8")
PROJECT_README = (PROJECT / "README.md").read_text(encoding="utf-8")
EXAMPLE = (BACKEND / ".env.example").read_text(encoding="utf-8")

DEFAULTS = {name: field.default for name, field in Settings.model_fields.items()}
SET_BY_RENDER = {"RENDER"}
# Used by docker-compose, the demo account script and the Hugging Face library.
NOT_IN_SETTINGS = {
    "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB",
    "DEMO_ADMIN_PASSWORD", "DEMO_USER_PASSWORD", "HF_TOKEN",
}


def as_text(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def table_defaults():
    """Read the settings table of the backend README. A row can hold two settings."""
    found = {}
    section = README.split("## Environment Variables\n", 1)[1].split("\n## ", 1)[0]
    for row in section.splitlines():
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", row)[1:-1]]
        if len(cells) == 3 and cells[0].startswith("`"):
            names = re.findall(r"`(\w+)`", cells[0])
            values = re.findall(r"`([^`]*)`", cells[2]) or [None] * len(names)
            assert len(names) == len(values), row
            found.update(zip(names, values))
    return found


def test_the_readme_table_lists_every_setting():
    assert set(DEFAULTS) - SET_BY_RENDER - set(table_defaults()) == set()
    assert set(table_defaults()) - set(DEFAULTS) - NOT_IN_SETTINGS == set()


def test_the_readme_table_names_the_real_defaults():
    # None: the table explains in words that the value must be set.
    wrong = {name: (value, as_text(DEFAULTS[name])) for name, value in table_defaults().items()
             if name in DEFAULTS and value is not None and value != as_text(DEFAULTS[name])}
    assert wrong == {}


def test_the_project_readme_names_the_real_defaults():
    named = re.findall(r"`([A-Z_]+)`: [^\n]*\(default `([^`]+)`\)", PROJECT_README)
    assert len(named) >= 5
    assert {name: value for name, value in named if value != as_text(DEFAULTS[name])} == {}


def test_the_example_file_holds_the_real_defaults():
    example = dict(re.findall(r"^(?:# )?([A-Z_]+)=(.*)$", EXAMPLE, re.MULTILINE))
    assert set(example) - set(DEFAULTS) - NOT_IN_SETTINGS == set()
    assert {name: value for name, value in example.items()
            if name in DEFAULTS and value != as_text(DEFAULTS[name])} == {}


def test_the_model_table_matches_the_manifest():
    models = json.loads((BACKEND / DEFAULTS["MODEL_MANIFEST_PATH"]).read_text(encoding="utf-8"))["models"]
    expected = [(model["priority"], "Startup" if model["priority"] <= DEFAULTS["STARTUP_MODEL_LOAD_LIMIT"] else "Lazy",
                 model["ensemble_weight"]) for model in models]
    rows = re.findall(r"^\| [^|]+ \| (\d) \| (Startup|Lazy) \| ([\d.]+) \|$", README, re.MULTILINE)
    assert [(int(priority), loading, float(weight)) for priority, loading, weight in rows] == expected


def test_the_readme_lists_every_database_migration():
    files = sorted(path.stem for path in (BACKEND / "alembic" / "versions").glob("0*.py"))
    assert re.findall(r"^\| `(\d{4}_\w+)` \|", README, re.MULTILINE) == files


@pytest.mark.parametrize("text", [README, PROJECT_README], ids=["backend", "project"])
def test_the_readme_names_the_real_database_image(text):
    image = re.search(r"image: (\S+)", (PROJECT / "docker-compose.yml").read_text(encoding="utf-8")).group(1)
    assert image in text
    assert "postgres:16-alpine" not in text


def test_the_search_example_uses_the_real_limits():
    assert f">= {DEFAULTS['RAG_SIMILARITY_THRESHOLD']}" in README
    assert f"LIMIT {DEFAULTS['RAG_CANDIDATE_POOL_SIZE']};" in README


@pytest.mark.parametrize("text", [README, PROJECT_README], ids=["backend", "project"])
def test_the_readme_says_that_loading_the_knowledge_is_a_choice(text):
    assert "AUTO_INGEST_ON_STARTUP" in text
    assert "checks knowledge base ingestion on startup" not in text


def test_every_setting_is_used():
    """A setting that nothing reads promises something that does not happen."""
    code = "\n".join(path.read_text(encoding="utf-8") for path in (BACKEND / "app").rglob("*.py")
                     if path.name != "settings.py")
    code += (BACKEND / "app/core/settings.py").read_text(encoding="utf-8").split("@field_validator", 1)[1]
    used = {name for name in DEFAULTS if re.search(rf'(?:\.|"){name}\b', code)}
    assert set(DEFAULTS) - used - SET_BY_RENDER == set()
