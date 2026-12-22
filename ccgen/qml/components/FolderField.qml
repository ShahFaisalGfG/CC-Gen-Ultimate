import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// Where results are saved, for a FormRow: the folder's path in a read-only box ("Same folder as
// each source file" while none is set), Browse..., and a button that goes back to saving beside
// each source. `picked` gives the folder Browse chose as a file URL; `cleared` asks for no folder.
RowLayout {
    id: field

    property string folder: ""
    property string dialogTitle: "Choose a folder"
    // What a screen reader calls the path, such as "Save to".
    property string accessibleName: ""

    signal picked(url folder)
    signal cleared()

    Layout.fillWidth: true
    spacing: Theme.spaceSm

    FolderDialog {
        id: picker
        title: field.dialogTitle
        onAccepted: field.picked(picker.selectedFolder)
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: Theme.controlHeight
        radius: Theme.radius
        color: Theme.surfaceAlt
        border.width: 1
        border.color: Theme.border

        Text {
            textFormat: Text.PlainText
            anchors.fill: parent
            // The format chips' inset, so the path lines up with their labels.
            anchors.leftMargin: Theme.spaceMd
            anchors.rightMargin: Theme.spaceMd
            verticalAlignment: Text.AlignVCenter
            text: field.folder || "Same folder as each source file"
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            color: field.folder ? Theme.text : Theme.textMuted
            elide: Text.ElideMiddle
            Accessible.role: Accessible.StaticText
            Accessible.name: field.accessibleName + ": " + text
        }
    }
    AppButton {
        text: "Browse..."
        onClicked: picker.open()
    }
    AppButton {
        kind: "ghost"
        iconName: "cancel"
        toolTipText: "Save next to each source file instead"
        visible: field.folder.length > 0
        onClicked: field.cleared()
    }
}
