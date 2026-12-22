import json
import re
from pathlib import Path

import pytest

import cutter_slicer
from cutter_slicer.core.messages import TEXTS, Message, UserError, message

SOURCE = Path(cutter_slicer.__file__).parent
LOCALES = Path(__file__).parents[3] / "frontend/src/i18n/locales"


def test_every_code_is_used_and_exists():
    code = "\n".join(p.read_text("utf-8") for p in SOURCE.rglob("*.py") if p.name != "messages.py")
    used = set(re.findall(r'\b(?:\w+Error|Conflict|message|kind)\(\s*"(\w+)"', code))
    assert used <= TEXTS.keys()
    assert [name for name in TEXTS if f'"{name}"' not in code] == []


@pytest.mark.skipif(not LOCALES.is_dir(), reason="needs the frontend")
def test_translations_are_complete():
    files = list(LOCALES.glob("server.*.json"))
    assert files
    for path in files:
        translated = json.loads(path.read_text("utf-8"))
        assert translated.keys() == TEXTS.keys()
        for code, text in TEXTS.items():
            values = set(re.findall(r"\{(\w+)", text))
            assert set(re.findall(r"\{\{(\w+)\}\}", translated[code])) == values, code


def test_a_message_inside_another_survives_saving():
    size = message("cutterTooLarge", width=181.04, depth=20, bedWidth=180, bedDepth=180)
    outer = message("configTestFailed", reason=size)
    assert outer.text.startswith("Calculating a small test print failed. The cutter doesn't fit")
    assert "181.0 × 20.0 mm, and the bed is 180 × 180 mm" in outer.text
    saved = Message.model_validate(outer.model_dump_json())
    assert saved == outer
    assert saved.params["reason"].code == "cutterTooLarge"


def test_messages_saved_by_older_versions():
    assert Message.model_validate(TEXTS["printerBusy"]) == message("printerBusy")
    old = Message.model_validate("Slicing took longer than 300 seconds.")
    assert (old.code, old.text) == (None, "Slicing took longer than 300 seconds.")
    removed = message("printerBusy").model_dump_json().replace("printerBusy", "gone")
    assert Message.model_validate(removed).code is None


def test_values_with_braces_stay_as_they_are():
    assert message("slicerReported", output="{x}").text == "PrusaSlicer reported: {x}"


def test_an_error_keeps_the_message_it_was_given():
    problem = message("printerBusy")
    assert UserError(problem).message is problem
    assert str(UserError("printerBusy", "why")) == problem.text
