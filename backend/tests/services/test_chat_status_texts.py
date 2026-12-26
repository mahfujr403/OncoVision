"""While an answer is made, the chat shows a status text. It must not claim a clinical check, because nobody does one."""

import inspect
import re

from app.services import chat_service


def test_no_status_text_claims_a_clinical_check():
    texts = re.findall(r'"stage": "\w+", "message": "([^"]+)"', inspect.getsource(chat_service))
    assert len(texts) >= 6
    assert [text for text in texts if re.search(r"clinical|specimen", text, re.IGNORECASE)] == []
