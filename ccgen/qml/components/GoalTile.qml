import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One goal on the Home page (Captions, Dub): an icon, its name, and what it does. The tiles work as
// a radio group: only the chosen one is a Tab stop, and the page moves between them with the arrows.
AbstractButton {
    id: tile

    property string iconName: ""
    property string description: ""
    property bool chosen: false

    implicitWidth: 156
    implicitHeight: column.implicitHeight + 2 * Theme.spaceMd
    padding: Theme.spaceMd
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: tile.enabled ? 1 : 0.55
    scale: tile.down ? Theme.pressScale : 1
    Behavior on scale { NumberAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }

    Accessible.role: Accessible.RadioButton
    Accessible.name: tile.text
    Accessible.description: tile.description
    Accessible.checkable: true
    Accessible.checked: tile.chosen

    contentItem: ColumnLayout {
        id: column
        spacing: 2

        Icon {
            Layout.bottomMargin: Theme.spaceXs
            name: tile.iconName
            size: Theme.fontTitle
            color: tile.chosen ? Theme.accent : Theme.textMuted
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: tile.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            font.weight: Font.DemiBold
            color: Theme.text
            elide: Text.ElideRight
            Accessible.ignored: true
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.fillHeight: true
            text: tile.description
            font.family: Theme.fontFamilySmall
            font.pixelSize: Theme.fontCaption
            color: Theme.textMuted
            wrapMode: Text.WordWrap
            Accessible.ignored: true
        }
    }

    background: Rectangle {
        radius: Theme.radiusLarge
        color: tile.chosen ? Theme.accentSoft : tile.hovered ? Theme.surfaceHover : Theme.surface
        border.width: tile.chosen ? 2 : 1
        border.color: tile.chosen ? Theme.accentFill : tile.hovered ? Theme.borderStrong : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -Theme.focusRingGap
            radius: parent.radius + Theme.focusRingGap
            color: "transparent"
            border.width: Theme.focusRingWidth
            border.color: Theme.focusRing
            visible: tile.visualFocus
        }
    }
}
