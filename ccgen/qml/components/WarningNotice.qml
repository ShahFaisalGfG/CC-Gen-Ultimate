import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// A warning line: an icon, a one-line message that shows in full on hover when cut short, and
// any children (action buttons) at the end of the line. It matches UpdateNotice's look;
// UpdateNotice does not build on it because that file is kept identical in the sister apps.
Rectangle {
    id: notice

    property string iconName: "warning"
    property string text: ""
    // The items at the end of the line. They keep their width; the message is cut short instead.
    default property alias trailing: trailingRow.data

    // Room around its buttons, so they never touch the notice's edge.
    implicitHeight: row.implicitHeight + 2 * Theme.spaceSm
    radius: Theme.radius
    color: Theme.warningSoft
    border.width: 1
    border.color: Qt.alpha(Theme.warning, 0.25)

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.spaceMd
        anchors.rightMargin: Theme.spaceSm
        spacing: Theme.spaceSm

        SeverityIcon {
            Layout.minimumWidth: implicitWidth
            name: notice.iconName
            tone: "warning"
        }
        Text {
            id: message
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: notice.text
            elide: Text.ElideRight
            maximumLineCount: 1
            font.family: Theme.fontFamilySmall
            font.pixelSize: Theme.fontCaption
            color: Theme.text
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            HoverHandler { id: messageHover }
            ToolTip.visible: messageHover.hovered && message.truncated
            ToolTip.text: message.text
            ToolTip.delay: 500
        }
        RowLayout {
            id: trailingRow
            Layout.minimumWidth: implicitWidth
            spacing: Theme.spaceSm
        }
    }
}
