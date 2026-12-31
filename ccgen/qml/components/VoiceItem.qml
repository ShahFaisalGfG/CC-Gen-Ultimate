import QtQuick
import QtQuick.Layouts

// One voice in the Voices page: a Play button, its name, and what it may be used for. A saved voice
// can also be saved to a file, renamed, and removed.
Item {
    id: item

    property string name: ""
    property string detail: ""
    property bool playing: false
    property bool preparing: false
    // False while there is no sound to play yet.
    property bool playable: true
    // "Any use" and the like, with the page that says so; "" for a saved voice.
    property string useText: ""
    property bool anyUse: true
    property bool own: false

    // The voice can be taken to the Speak page.
    property bool speaks: false

    signal playRequested()
    signal speakRequested()
    signal licenceRequested()
    signal exportRequested()
    signal renameRequested()
    signal removeRequested()

    implicitHeight: 52
    Accessible.role: Accessible.ListItem
    Accessible.name: item.name + (item.useText ? ", " + item.useText : "")

    RowBackground { anchors.fill: parent; card: true; hovered: hover.hovered; selected: item.playing }
    HoverHandler { id: hover }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.spaceSm
        anchors.rightMargin: Theme.spaceSm
        spacing: Theme.spaceMd

        AppButton {
            visible: !item.preparing
            enabled: item.playable
            kind: "ghost"
            round: true
            iconName: item.playing ? "stop" : "play"
            toolTipText: (item.playing ? "Stop " : "Play ") + item.name
            onClicked: item.playRequested()
        }
        Spinner {
            Layout.leftMargin: 7
            Layout.rightMargin: 7
            visible: item.preparing
            running: item.preparing
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: item.name
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.text
                elide: Text.ElideRight
                Accessible.ignored: true
            }
            Text {
                Layout.fillWidth: true
                visible: text.length > 0
                textFormat: Text.PlainText
                text: item.detail
                horizontalAlignment: Text.AlignLeft
                font.family: Theme.fontFamilySmall
                font.pixelSize: Theme.fontCaption
                color: Theme.textMuted
                elide: Text.ElideRight
                Accessible.ignored: true
            }
        }
        AppButton {
            visible: item.useText.length > 0
            kind: "ghost"
            compact: true
            text: item.useText
            iconName: item.anyUse ? "check" : "info"
            toolTipText: "Read this voice's licence in your browser"
            onClicked: item.licenceRequested()
        }
        AppButton {
            visible: item.speaks
            kind: "ghost"
            compact: true
            iconName: "speaker"
            toolTipText: "Speak a text with " + item.name
            onClicked: item.speakRequested()
        }
        AppButton {
            visible: item.own
            kind: "ghost"
            compact: true
            iconName: "save"
            toolTipText: "Export " + item.name + " to a file"
            onClicked: item.exportRequested()
        }
        AppButton {
            visible: item.own
            kind: "ghost"
            compact: true
            iconName: "edit"
            toolTipText: "Rename " + item.name
            onClicked: item.renameRequested()
        }
        AppButton {
            visible: item.own
            kind: "ghost"
            compact: true
            iconName: "delete"
            toolTipText: "Remove " + item.name
            onClicked: item.removeRequested()
        }
    }
}
