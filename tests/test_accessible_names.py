# test_accessible_names.py - what a screen reader is told where the control doesn't say it by itself

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QAccessible
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtWidgets import QApplication

QML = Path(__file__).resolve().parents[1] / "ccgen" / "qml"


@pytest.fixture
def heard():
    """Screen reader support, which Qt starts only when one asks for it."""
    app = QCoreApplication.instance() or QApplication([])
    active = QAccessible.isActive()
    QAccessible.setActive(True)
    yield app
    QAccessible.setActive(active)


def test_a_number_box_says_what_it_is(heard):
    """The keyboard is in the text box inside the control, which has no name of its own."""
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    code = 'import QtQuick\nimport "components"\nWindow { StyledSpinBox { Accessible.name: "Lines"; toolTipText: "Two fit" } }'
    component.setData(code.encode(), QUrl.fromLocalFile(str(QML / "Shown.qml")))
    window = component.create()
    assert isinstance(window, QQuickWindow), component.errorString()
    window.show()
    box = next(item for item in window.findChildren(QQuickItem) if item.inherits("QQuickTextInput"))
    told = QAccessible.queryAccessibleInterface(box)
    assert (told.text(QAccessible.Text.Name), told.text(QAccessible.Text.Description)) == ("Lines", "Two fit")
    window.close()
    window.deleteLater()


def test_a_project_s_buttons_say_which_project_they_act_on():
    text = (QML / "components" / "ProjectItem.qml").read_text(encoding="utf-8")
    buttons = re.findall(r"^( *)AppButton \{\n(.*?)^\1\}", text, re.MULTILINE | re.DOTALL)
    assert len(buttons) == 3
    assert all("Accessible.description: item.project.name" in body for _indent, body in buttons)
