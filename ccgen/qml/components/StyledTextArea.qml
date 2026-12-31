import QtQuick
import QtQuick.Controls

// A box for a longer text in Theme colors: it grows with its text up to `maximumHeight`, then scrolls.
// Tab moves on to the next control. The look matches StyledTextField.
Rectangle {
    id: field

    property alias text: input.text
    property alias input: input
    property string placeholderText: ""
    property string accessibleName: ""
    property int minimumHeight: 140
    property int maximumHeight: 320

    // The user typed, pasted, or cut something.
    signal edited()

    implicitHeight: Math.min(field.maximumHeight, Math.max(field.minimumHeight, input.implicitHeight))
    radius: Theme.radius
    color: input.enabled ? Theme.surface : Theme.surfaceAlt
    border.width: 1
    border.color: Theme.border

    Flickable {
        id: view
        anchors.fill: parent
        contentWidth: width
        contentHeight: input.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: AppScrollBar {}

        TextArea.flickable: TextArea {
            id: input
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            selectByMouse: true
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            color: input.enabled ? Theme.text : Theme.textMuted
            leftPadding: 10
            rightPadding: 14
            topPadding: 8
            bottomPadding: 10
            background: null
            Accessible.name: field.accessibleName || field.placeholderText
            onTextChanged: if (input.activeFocus) field.edited()
            Keys.onTabPressed: event => {
                input.nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                event.accepted = true
            }
            Keys.onBacktabPressed: event => {
                input.nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
                event.accepted = true
            }
        }
    }

    // As in StyledTextField: the Material style's own placeholder floats over the box's edge.
    Text {
        x: input.leftPadding
        y: input.topPadding
        width: parent.width - 2 * x
        visible: input.length === 0
        textFormat: Text.PlainText
        text: field.placeholderText
        font: input.font
        color: Theme.textMuted
        elide: Text.ElideRight
        Accessible.ignored: true
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: Theme.radius / 2
        anchors.rightMargin: Theme.radius / 2
        height: input.activeFocus ? 2 : 1
        color: input.activeFocus ? Theme.accentFill : input.enabled ? Theme.inputBorder : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.motionFast } }
    }
}
