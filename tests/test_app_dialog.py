# test_app_dialog.py - Enter in the app's dialogs (qml/components/AppDialog.qml)

from pathlib import Path

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

QML = Path(__file__).resolve().parents[1] / "ccgen" / "qml"
_CODE = """import QtQuick
import QtQuick.Controls
import "components"
Window {
    id: win
    width: 600; height: 400
    property int done: 0
    property alias dialog: dialog
    function openWith(kind, ready, field) {
        dialog.actionKind = kind; dialog.actionEnabled = ready
        dialog.open()
        (field === "switch" ? choice : words).forceActiveFocus()
    }
    AppDialog {
        id: dialog
        objectName: "dialog"
        title: "Save"
        standardButtons: Dialog.Cancel
        actionText: "Save"
        onActionTriggered: win.done += 1
        Column { TextField { id: words } AppSwitch { id: choice } }
    }
}"""


@pytest.fixture
def window(qapp):
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(_CODE.encode(), QUrl.fromLocalFile(str(QML / "Shown.qml")))
    shown = component.create()
    assert isinstance(shown, QQuickWindow), component.errorString()
    shown.show()
    shown.requestActivate()
    yield shown
    shown.close()
    shown.deleteLater()
    qapp.processEvents()


@pytest.mark.parametrize("kind, ready, field, pressed", [
    ("primary", True, "text", 1), ("primary", True, "switch", 1),
    ("primary", False, "text", 0),  # not ready yet
    ("danger", True, "text", 0),  # removing something takes a click on its button
])
def test_enter_presses_the_dialogs_own_button(window, kind, ready, field, pressed):
    dialog = window.findChild(QObject, "dialog")
    QMetaObject.invokeMethod(window, "openWith", *(Q_ARG("QVariant", value) for value in (kind, ready, field)))
    for _ in range(100):
        if dialog.property("opened"):
            break
        QTest.qWait(20)
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert window.property("done") == pressed
