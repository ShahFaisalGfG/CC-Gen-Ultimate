# test_task_page.py - the Workflow page scrolls to its last option

from pathlib import Path

_PAGE = Path(__file__).resolve().parent.parent / "ccgen" / "qml" / "pages" / "TaskPage.qml"


def test_the_options_say_how_tall_they_are():
    """A ScrollView with two children (the options, and the one that follows the keyboard) can't
    tell its own height, and then doesn't scroll at all."""
    text = _PAGE.read_text(encoding="utf-8")
    assert "contentHeight: settingsPageColumn.implicitHeight" in text
