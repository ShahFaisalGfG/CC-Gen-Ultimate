pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Combo box for {label, code} option lists. Bind `value` to the option it shows; the box
// follows it as it changes and flags a value missing from the list instead of silently showing
// another one. `readiness` maps a code to true (downloaded) or false (downloads on first use)
// and adds a badge to that row and to the tooltip. With `placeholderText`, a value missing from
// the list shows the placeholder (an unanswered choice); `mustChoose` then flags it as required.
ComboBox {
    id: control

    property var value: undefined
    property var readiness: ({})
    property string accessibleName: ""
    property string toolTipText: ""
    property string placeholderText: ""
    property bool mustChoose: false
    readonly property bool valueMissing: control.value !== undefined && control.value !== null
        && control.placeholderText.length === 0 && control.count > 0 && control.indexOfValue(control.value) < 0
    readonly property bool choiceMissing: control.mustChoose && control.currentIndex < 0
    readonly property bool _warn: control.valueMissing || control.choiceMissing

    function selectCode(code) {
        var idx = control.indexOfValue(code)
        if (idx >= 0) control.currentIndex = idx
        else if (control.placeholderText.length > 0) control.currentIndex = -1
    }

    function _sync() {
        if (control.value !== undefined) control.selectCode(control.value)
    }

    onValueChanged: control._sync()
    // A new model resets the selection after these handlers run, so re-select once it settles.
    onModelChanged: Qt.callLater(control._sync)
    onCountChanged: Qt.callLater(control._sync)
    Component.onCompleted: control._sync()

    function _badge(code) {
        var ready = control.readiness[code]
        if (ready === undefined) return ""
        return ready ? "Downloaded" : "Downloads on first use"
    }

    // The tooltip: a missing or required choice, then toolTipText and the shown choice's badge.
    // It shows whenever any part has text, so a box without toolTipText still warns.
    readonly property string _tip: {
        var badge = control._badge(control.currentValue)
        var about = [control.toolTipText, badge ? control.currentText + ": " + badge.toLowerCase() + "." : ""]
            .filter(part => part.length > 0).join("\n")
        if (control.choiceMissing) about = about.length > 0 ? "Required. " + about : "Required."
        return (control.valueMissing ? "Your saved choice isn't available any more. Pick another." : "")
            + (control.valueMissing && about.length > 0 ? "\n" : "") + about
    }

    textRole: "label"
    valueRole: "code"
    implicitHeight: Theme.controlHeight
    font.family: Theme.fontFamily
    font.pixelSize: Theme.fontBody
    hoverEnabled: true

    TypeAhead { id: typeAhead; box: control }
    Keys.onPressed: event => event.accepted = typeAhead.take(event)

    Accessible.name: control.accessibleName
    Accessible.description: control._tip

    ToolTip.visible: control._tip.length > 0 && !control.popup.visible && (control.hovered || control.visualFocus)
    ToolTip.text: control._tip
    ToolTip.delay: 600
    ToolTip.timeout: control.hovered ? -1 : Theme.focusTipTimeout

    contentItem: Text {
        textFormat: Text.PlainText
        leftPadding: 10
        rightPadding: control.indicator.width + 6
        readonly property bool showsPlaceholder: control.currentIndex < 0 && control.placeholderText.length > 0
        text: showsPlaceholder ? control.placeholderText : control.displayText
        font: control.font
        color: control.enabled && !showsPlaceholder ? Theme.text : Theme.textMuted
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        Accessible.ignored: true
    }

    indicator: Icon {
        x: control.width - width - 10
        y: (control.height - height) / 2
        name: "chevronDown"
        size: Theme.iconXs
        color: Theme.textMuted
    }

    // Draws attention to a value the app changed on its own (for example after a test picked it):
    // the box glows in the accent color twice and fades back. Its timings don't follow Theme.motion:
    // the glow tells the user something changed, so it stays when Windows' animations are off.
    function flash() { flashAnimation.restart() }

    SequentialAnimation {
        id: flashAnimation
        loops: 2
        NumberAnimation { target: flashFill; property: "opacity"; to: 0.3; duration: 250; easing.type: Easing.OutQuad }
        NumberAnimation { target: flashFill; property: "opacity"; to: 0; duration: 850; easing.type: Easing.InQuad }
    }

    background: Rectangle {
        radius: Theme.radius
        // Disabled boxes take the muted fill, so the whole box reads as disabled, text and all.
        color: !control.enabled ? Theme.surfaceAlt : control.hovered ? Theme.surfaceHover : Theme.surface
        border.width: control.visualFocus || control._warn || flashFill.opacity > 0 ? 2 : 1
        border.color: control.visualFocus ? Theme.focusRing
            : control._warn ? Theme.warning
            : flashFill.opacity > 0 ? Theme.accent
            : control.enabled ? Theme.inputBorder : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.motionFast } }
        Behavior on border.color { ColorAnimation { duration: Theme.motionFast } }

        Rectangle {
            id: flashFill
            anchors.fill: parent
            radius: parent.radius
            color: Theme.accent
            opacity: 0
        }
    }

    delegate: ItemDelegate {
        id: row
        required property var modelData
        required property int index

        readonly property string badge: control._badge(row.modelData[control.valueRole])

        // Inside the popup's padding, so a row's hover keeps clear of its border.
        width: control.popup.availableWidth - popupBar.lane
        height: Theme.controlHeight - 2
        // AppMenuItem's insets, in place of Material's wider list padding.
        leftPadding: Theme.spaceMd
        rightPadding: Theme.spaceMd
        topPadding: 0
        bottomPadding: 0
        highlighted: control.highlightedIndex === row.index
        Accessible.name: row.modelData[control.textRole] + (row.badge ? ", " + row.badge : "")

        contentItem: RowLayout {
            spacing: Theme.spaceSm
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: row.modelData[control.textRole]
                font.family: control.font.family
                font.pixelSize: control.font.pixelSize
                // The choice in place shows in the accent, as the app's other lists mark theirs.
                font.weight: row.index === control.currentIndex ? Font.DemiBold : Font.Normal
                color: row.index === control.currentIndex ? Theme.accent : Theme.text
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }
            Icon {
                visible: row.badge.length > 0
                name: control.readiness[row.modelData[control.valueRole]] ? "completed" : "download"
                size: Theme.iconSm
                color: control.readiness[row.modelData[control.valueRole]] ? Theme.success : Theme.textMuted
            }
        }
        // Rows as AppMenuItem draws them: one height, radius, and hover across the app's lists.
        background: Rectangle {
            radius: Theme.radius
            color: row.highlighted || row.hovered ? Theme.surfaceHover : Qt.alpha(Theme.surfaceHover, 0)
            Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
        }
    }

    popup: Popup {
        y: control.height + 2
        width: Math.max(control.width, 220)
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 320)
        padding: 4
        // Keeps the list inside the window; near the bottom edge it shifts up instead of
        // opening off-screen.
        margins: Theme.spaceSm
        // Fades and grows in a touch, as the app's menus do (still while motion is off).
        enter: Transition {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.motionFast; easing.type: Theme.easeOut }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Theme.motionMedium; easing.type: Theme.easeOut }
        }
        exit: Transition {
            NumberAnimation { property: "opacity"; to: 0; duration: Theme.motionFast; easing.type: Theme.easeOut }
        }

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            ScrollBar.vertical: AppScrollBar { id: popupBar }
        }

        background: Rectangle {
            radius: Theme.radiusLarge
            color: Theme.surface
            border.width: 1
            border.color: Theme.borderStrong
        }
    }
}
