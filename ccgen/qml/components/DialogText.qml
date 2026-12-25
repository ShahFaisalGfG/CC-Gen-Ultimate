import QtQuick
import QtQuick.Layouts

// The sentence a question dialog asks or explains with.
ColumnLayout {
    property alias text: sentence.text

    anchors.fill: parent

    Text {
        id: sentence
        Layout.fillWidth: true
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontBody
        color: Theme.text
    }
}
