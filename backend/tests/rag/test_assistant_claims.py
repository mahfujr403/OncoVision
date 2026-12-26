"""What the assistant is told about OncoVision and its developer.

It must call OncoVision a research prototype and give no accuracy figure.
"""

import re
from pathlib import Path

import pytest

from app.llm import prompts as llm_prompts
from app.main import DESCRIPTION
from app.rag import prompts as rag_prompts
from app.rag import safety
from app.rag.safety import SafetyEvaluator

KNOWLEDGE = Path(safety.__file__).parent / "knowledge_base"

BANNED = {
    "accuracy figure": r"accura\w*[^.\n]{0,40}\d|\d\s*%[^.\n]{0,40}accura",
    "clinical product": r"decision[ -]support|CDSS|triage|enterprise|second opinion|clinical (?:workflow|audit|dashboard|metric)",
    "praise": r"flawless|industry-leading|state-of-the-art|cutting-edge|premier|unparalleled|revolutioni[sz]e|significantly outperform|innovative",
    "unmeasured speed": r"real[ -]time|sub-?\d*-?second",
    "wrong technical word": r"calibrated|adaptive ensemble",
}
OWN_FILES = [
    *sorted((KNOWLEDGE / "platform_info").glob("*.md")),
    *sorted((KNOWLEDGE / "developer_info").glob("*.md")),
]


def instructions() -> dict[str, str]:
    texts = {
        f"{module.__name__}.{name}": value
        for module in (llm_prompts, rag_prompts, safety)
        for name, value in vars(module).items()
        if name.isupper() and isinstance(value, str)
    }
    evaluator = SafetyEvaluator()
    for question in ("Does this mean I definitely have cancer?", "Is this prediction reliable?"):
        texts[question] = evaluator.evaluate_query(question, has_prediction=True).boundary_guidance or ""
    return texts | {"API description": DESCRIPTION}


@pytest.mark.parametrize("kind", BANNED)
@pytest.mark.parametrize("name", instructions())
def test_instructions_make_no_unsupported_claim(name, kind):
    assert re.findall(BANNED[kind], instructions()[name], re.IGNORECASE) == []


@pytest.mark.parametrize("kind", BANNED)
@pytest.mark.parametrize("path", OWN_FILES, ids=lambda path: path.stem)
def test_own_knowledge_makes_no_unsupported_claim(path: Path, kind):
    # The title of a paper is quoted as published
    text = path.read_text(encoding="utf-8").replace("Revolutionizing Aquatic Epidemiology", "")
    assert re.findall(BANNED[kind], text, re.IGNORECASE) == []


@pytest.mark.parametrize("path", OWN_FILES, ids=lambda path: path.stem)
def test_own_knowledge_has_no_percentage(path: Path):
    assert re.findall(r"\d\s*%", path.read_text(encoding="utf-8")) == []


def test_the_three_own_files_were_checked():
    assert len(OWN_FILES) == 3


def test_the_assistant_introduces_a_research_prototype():
    for text in (
        rag_prompts.GROUNDED_RAG_SYSTEM_PROMPT,
        llm_prompts.SUMMARY_SYSTEM_PROMPT,
        safety.CLASSIFIER_BOUNDARY_GUIDANCE,
        (KNOWLEDGE / "platform_info" / "oncovision_about.md").read_text(encoding="utf-8"),
    ):
        assert "research prototype" in text
        assert "not clinically validated" in text


def test_old_figures_in_stored_text_are_not_repeated():
    """The database can still hold the old text until it is replaced."""
    assert "Never give an accuracy figure for OncoVision" in rag_prompts.GROUNDED_RAG_SYSTEM_PROMPT


def test_a_developer_question_describes_the_project_correctly():
    prompt = rag_prompts.build_grounded_user_prompt("Who developed you?", "")
    assert "research prototype" in prompt
