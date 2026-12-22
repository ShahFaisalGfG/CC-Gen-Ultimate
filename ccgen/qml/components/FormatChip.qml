import QtQuick
import QtQuick.Controls

// A toggle chip for picking output formats. Behaves as a checkbox for keyboard (Space) and
// screen readers, and shows its state with a check mark, not color alone. Hover and press wash
// over its fill as they do on AppButton, a press sinks it in slightly, and checking it grows the
// chip to make room for the check mark, which springs in.
AbstractButton {
    id: chip

    property string description: ""

    // The room the check mark takes, eased so neighbouring chips slide over instead of jumping.
    property real _checkRoom: chip.checked ? Theme.iconSm + Theme.spaceXs : 0
    Behavior on _checkRoom { NumberAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }

    checkable: true
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    leftPadding: Theme.spaceMd
    rightPadding: Theme.spaceMd
    topPadding: 0
    bottomPadding: 0
    implicitHeight: Theme.controlCompact
    implicitWidth: chip.leftPadding + chip._checkRoom + label.implicitWidth + chip.rightPadding
    scale: chip.down ? Theme.pressScale : 1
    Behavior on scale { NumberAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }

    Accessible.role: Accessible.CheckBox
    Accessible.name: chip.text
    Accessible.description: chip.description
    Accessible.checkable: true
    Accessible.checked: chip.checked

    ToolTip.visible: chip.description.length > 0 && (chip.hovered || chip.visualFocus)
    ToolTip.text: chip.description
    ToolTip.delay: 600
    ToolTip.timeout: chip.hovered ? -1 : Theme.focusTipTimeout

    contentItem: Item {
        implicitHeight: label.implicitHeight

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            // Distance-field text keeps the glyph sharp while it scales.
            renderType: Text.QtRendering
            name: "check"
            size: Theme.iconSm
            color: Theme.accent
            opacity: chip.checked ? 1 : 0
            scale: chip.checked ? 1 : 0.5
            Behavior on opacity { NumberAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
            Behavior on scale { NumberAnimation { duration: Theme.motionMedium; easing.type: Theme.easeSpring } }
        }
        Text {
            id: label
            textFormat: Text.PlainText
            x: chip._checkRoom
            anchors.verticalCenter: parent.verticalCenter
            text: chip.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            font.weight: chip.checked ? Font.DemiBold : Font.Normal
            color: chip.checked ? Theme.accent : Theme.text
            Behavior on color { ColorAnimation { duration: Theme.motionFast } }
            Accessible.ignored: true
        }
    }

    background: Rectangle {
        id: fill
        radius: height / 2
        color: chip.checked ? Theme.accentSoft : Theme.surface
        border.width: 1
        border.color: chip.checked ? Theme.accent : chip.hovered ? Theme.borderStrong : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
        Behavior on border.color { ColorAnimation { duration: Theme.motionFast } }

        // Hover and press over either fill, as AppButton draws them.
        Rectangle {
            anchors.fill: parent
            radius: fill.radius
            color: chip.down ? Theme.pressLayer : chip.hovered ? Theme.hoverLayer : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
        }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -Theme.focusRingGap
            radius: height / 2
            color: "transparent"
            border.width: Theme.focusRingWidth
            border.color: Theme.focusRing
            opacity: chip.visualFocus ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.motionFast } }
        }
    }
}
