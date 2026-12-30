// qmllint disable unqualified
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// A notice that the chosen (or automatically chosen) model's licence must be accepted once,
// with a button that opens the licence, and for a cloning voice one that takes ZONOS3-Mini, which
// allows any use, in its place (`openVoiceChosen`). Hidden while `model` is "". Both answers are
// announced to screen readers, since the notice then disappears with the button that had focus.
Rectangle {
    id: banner

    // The model whose licence is pending: "omnivoice", "xtts", "nllb", or "" for none.
    property string model: ""
    readonly property var terms: banner.model ? prefsController.modelTerms(banner.model) : ({})
    signal openVoiceChosen()

    Layout.fillWidth: true
    Layout.preferredHeight: row.implicitHeight + 2 * Theme.spaceMd
    visible: banner.model !== ""
    radius: Theme.radius
    color: Theme.accentSoft

    ModelTermsDialog {
        id: termsDialog
        parent: Overlay.overlay
        model: banner.model || "omnivoice"
        onAccepted: message.Accessible.announce(termsDialog.terms.title + " accepted.")
    }

    GridLayout {
        id: row
        // The buttons go under the message in a narrow column, such as a workflow step's card.
        readonly property real buttonsWidth: (openVoice.visible ? openVoice.implicitWidth + Theme.spaceSm : 0)
            + review.implicitWidth
        anchors.fill: parent
        anchors.margins: Theme.spaceMd
        columns: row.width >= row.buttonsWidth + 160 ? 2 : 1
        columnSpacing: Theme.spaceMd
        rowSpacing: Theme.spaceSm
        Text {
            id: message
            Layout.fillWidth: true
            textFormat: Text.PlainText
            text: (banner.terms.title || "This model's licence") + " allows non-commercial use only."
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamilySmall
            font.pixelSize: Theme.fontCaption
            color: Theme.text
            Accessible.role: Accessible.StaticText
            Accessible.name: text
        }
        Flow {
            Layout.fillWidth: row.columns === 1
            Layout.preferredWidth: row.buttonsWidth
            spacing: Theme.spaceSm
            AppButton {
                id: openVoice
                text: "Use ZONOS3-Mini"
                visible: banner.model === "omnivoice" || banner.model === "xtts"
                toolTipText: "Clones voices too, and allows any use, commercial work included"
                onClicked: {
                    message.Accessible.announce("ZONOS3-Mini clones the voices now.")
                    banner.openVoiceChosen()
                }
            }
            AppButton {
                id: review
                text: "Review licence"
                onClicked: termsDialog.open()
            }
        }
    }
}
