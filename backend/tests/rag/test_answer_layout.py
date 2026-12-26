"""The answer check looks at one sentence at a time. It must not change how the answer is laid out."""

import pytest

from app.rag.generator import validate_and_filter_generated_response
from app.rag.retriever import RetrievedDocument

DEVELOPER_QUESTION = "Which publications does the developer Md. Mahfujur Rahman have, and who are the authors?"
SOURCES = {
    "S1": RetrievedDocument(
        content="Lung adenocarcinoma shows glandular differentiation and mucin production.",
        source="lung.md",
        topic="lung",
        similarity=0.9,
    )
}


def checked(answer: str, query: str = DEVELOPER_QUESTION) -> str:
    return validate_and_filter_generated_response(answer, SOURCES, query=query)[0]


@pytest.mark.parametrize(
    "line",
    [
        "- **Authors:** Md. Mahfujur Rahman, D. M. Asadujjaman, Mst. Jannatul Ferdous",
        '1. **"Recognizing Bangla Numerals"**',
        "10. **Forecasting Food Prices**",
        "- **Lepidic:** Tumor cells follow the alveolar walls. This pattern has a name.",
    ],
)
def test_a_line_stays_one_line(line):
    assert checked(line) == line


def test_separate_lines_stay_separate():
    answer = "The papers are:\n1. First paper\n2. Second paper"
    assert checked(answer) == answer


def test_a_wrong_sentence_is_still_removed_from_its_line():
    answer = (
        "Lung adenocarcinoma shows glandular differentiation [S1]. "
        "Bananas ripen quickly under tropical sunshine [S1]. "
        "It is a tissue class."
    )
    assert checked(answer, query="What is lung adenocarcinoma?") == (
        "Lung adenocarcinoma shows glandular differentiation [S1]. It is a tissue class."
    )


@pytest.mark.parametrize("line", ["3. Bananas ripen quickly under tropical sunshine [S1].",
                                  "Bananas, D. M. Bananas ripen quickly under tropical sunshine [S1]."])
def test_no_number_or_initial_stays_behind_when_its_sentence_is_removed(line):
    assert checked(line, query="What is lung adenocarcinoma?") == ""


def test_a_sentence_that_ends_in_a_capital_letter_does_not_cover_for_the_next_one():
    """Only an initial in a name belongs to the text behind it."""
    answer = (
        "Lung adenocarcinoma shows glandular differentiation and Napsin A. "
        "Bananas ripen quickly under tropical sunshine [S1]."
    )
    assert checked(answer, query="What is lung adenocarcinoma?") == (
        "Lung adenocarcinoma shows glandular differentiation and Napsin A."
    )
