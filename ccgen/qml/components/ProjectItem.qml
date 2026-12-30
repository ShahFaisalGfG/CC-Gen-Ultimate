import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One project in the Home page's list: what it is, how far it got, and what can be done with it now.
AbstractButton {
    id: item

    property var project: ({})
    // The running project's step and progress; -1 when this one isn't running.
    property real progress: -1
    property string stage: ""
    readonly property string status: item.project.status || ""
    // It runs outside this window, which can only watch it.
    readonly property bool elsewhere: !!item.project.elsewhere
    readonly property bool active: !item.elsewhere && (item.status === "running" || item.status === "queued")
    readonly property bool resumable: ["stopped", "failed", "new"].indexOf(item.status) >= 0

    signal continueRequested()
    signal stopRequested()
    signal removeRequested()

    readonly property string _state: {
        if (item.elsewhere) return "Running in another window or command"
        switch (item.status) {
        case "running": return item.stage || "Working..."
        case "queued": return "Waiting"
        case "review": return "Check the text"
        case "failed": return item.project.error || "Failed"
        case "stopped": return "Stopped"
        case "done": return item.project.changed ? "Edited, not updated yet" : "Done"
        default: return "Not started"
        }
    }

    implicitHeight: 60
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceSm
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.Button
    Accessible.name: item.project.name + ", " + item.project.what + ", " + item._state

    contentItem: RowLayout {
        spacing: Theme.spaceMd

        Rectangle {
            Layout.preferredWidth: Theme.fileBadge
            Layout.preferredHeight: Theme.fileBadge
            radius: Theme.radius
            color: Theme.accentSoft
            Icon {
                anchors.centerIn: parent
                name: item.project.icon || "page"
                size: Theme.iconLg
                color: Theme.accent
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: item.project.name || ""
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                font.weight: Font.DemiBold
                color: Theme.text
                elide: Text.ElideMiddle
                Accessible.ignored: true
            }
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: item.project.what + Theme.dot + item._state
                font.family: Theme.fontFamilySmall
                font.pixelSize: Theme.fontCaption
                color: item.status === "failed" ? Theme.danger : item.status === "review" ? Theme.warning : Theme.textMuted
                elide: Text.ElideRight
                Accessible.ignored: true
            }
            ProgressBar {
                Layout.fillWidth: true
                visible: item.progress >= 0
                from: 0
                to: 1
                value: Math.max(0, item.progress)
                Accessible.name: "Progress"
            }
        }
        AppButton {
            visible: item.resumable
            compact: true
            text: item.status === "new" ? "Start" : item.status === "failed" ? "Try again" : "Continue"
            Accessible.description: item.project.name
            onClicked: item.continueRequested()
        }
        AppButton {
            visible: item.active
            compact: true
            text: item.status === "queued" ? "Cancel" : "Stop"
            Accessible.description: item.project.name
            onClicked: item.stopRequested()
        }
        AppButton {
            visible: !item.active && !item.elsewhere
            kind: "ghost"
            compact: true
            iconName: "delete"
            toolTipText: "Remove this project"
            Accessible.description: item.project.name
            onClicked: item.removeRequested()
        }
    }

    background: RowBackground {
        card: true
        hovered: item.hovered
        focused: item.visualFocus
    }
}
