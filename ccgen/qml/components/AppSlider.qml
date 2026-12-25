import QtQuick
import QtQuick.Controls

// The app's slider (playback position, volume): a thin track filled to the value and a round handle
// that grows under the pointer and while dragged, 20 px tall in place of Material's 48 px touch area,
// so it sits in a bar beside compact buttons. `light` draws it over video. Keyboard focus rings the
// handle.
Slider {
    id: slider

    property bool light: false

    readonly property color _fill: !slider.enabled ? Theme.textMuted : slider.light ? Theme.overlayAccent : Theme.accent
    readonly property color _track: slider.light ? Theme.trackOnDark : Theme.border

    implicitWidth: 120
    implicitHeight: 20
    padding: 0
    leftPadding: 7
    rightPadding: 7
    hoverEnabled: true

    background: Rectangle {
        x: slider.leftPadding
        y: (slider.height - height) / 2
        width: slider.availableWidth
        height: slider.hovered || slider.pressed ? 5 : 4
        radius: height / 2
        color: slider._track
        Behavior on height { NumberAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }

        Rectangle {
            width: slider.visualPosition * parent.width
            height: parent.height
            radius: parent.radius
            color: slider._fill
            Behavior on color { ColorAnimation { duration: Theme.motionFast } }
        }
    }

    handle: Rectangle {
        x: slider.leftPadding + slider.visualPosition * slider.availableWidth - width / 2
        y: (slider.height - height) / 2
        width: 14
        height: 14
        radius: 7
        color: slider._fill
        border.width: slider.light ? 0 : 2
        border.color: Theme.surface
        scale: slider.pressed ? 1.2 : slider.hovered || slider.visualFocus ? 1.1 : 1
        Behavior on scale { NumberAnimation { duration: Theme.motionMedium; easing.type: Theme.easeSpring } }
        Behavior on color { ColorAnimation { duration: Theme.motionFast } }

        Rectangle {
            anchors.fill: parent
            anchors.margins: -Theme.focusRingGap
            radius: width / 2
            color: "transparent"
            border.width: Theme.focusRingWidth
            border.color: slider.light ? Theme.overlayText : Theme.focusRing
            opacity: slider.visualFocus ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.motionFast } }
        }
    }
}
