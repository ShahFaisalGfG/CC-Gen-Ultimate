pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

import "MediaTime.js" as MediaTime

// One line of a project: when it is said, who says it, and its text, which opens for editing in
// place. Ctrl+Enter saves an edit and Esc drops it. What is typed is handed to the page as it is
// typed (`drafted`), because a list lets go of a line that is scrolled away.
Item {
    id: line

    property int row: 0
    property real start: 0
    property string original: ""
    property string result: ""
    property bool edited: false
    // The result is other text than the original (a translation, another script).
    property bool hasResult: false
    // The speaker's name, or "" when the project has one speaker.
    property string speakerName: ""
    property bool speaks: false
    property bool editable: false
    property bool editing: false
    // While the line is edited: what was typed so far, and who says it.
    property string draftOriginal: ""
    property string draftResult: ""
    property int draftSpeaker: 0
    // Who can say it ([{label, code}]); empty when the project has one speaker.
    property var speakers: []
    // The line being played, and the keyboard's line in a list that has focus.
    property bool current: false
    property bool focused: false

    signal playRequested()
    signal editRequested()
    signal drafted(string original, string result, int speaker)
    signal editSaved()
    signal editDropped()
    signal sayAgainRequested()

    implicitHeight: body.implicitHeight + 2 * Theme.spaceSm

    Accessible.role: Accessible.ListItem
    Accessible.name: MediaTime.format(line.start) + (line.speakerName ? ", " + line.speakerName : "") + ": "
        + (line.hasResult && line.result ? line.result : line.original)

    // A line that comes back into view while it is edited opens again with what was typed.
    property bool _made: false
    Component.onCompleted: {
        line._made = true
        if (line.editing) line._open()
    }
    onEditingChanged: {
        if (!line._made) return
        if (line.editing) line._open()
        // The list takes the keyboard back only once neither box holds it.
        else originalBox.focus = resultBox.focus = false
    }

    // The window has shortcuts on Esc and Ctrl+Enter; while a line is edited they belong to it.
    function _isEditKey(event) {
        return event.key === Qt.Key_Escape
            || ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier) !== 0)
    }
    function _endEdit(event) {
        if (event.key === Qt.Key_Escape) line.editDropped()
        else line.editSaved()
        event.accepted = true
    }

    function _open() {
        var original = line.draftOriginal
        var result = line.draftResult
        originalBox.text = original
        resultBox.text = result
        var box = line.hasResult ? resultBox : originalBox
        box.forceActiveFocus()
        box.cursorPosition = box.length
    }

    RowBackground {
        anchors.fill: parent
        hovered: hover.hovered
        focused: line.focused && !line.editing
        selected: line.current
    }
    HoverHandler { id: hover }
    TapHandler {
        enabled: !line.editing
        onTapped: line.playRequested()
        onDoubleTapped: if (line.editable) line.editRequested()
    }

    RowLayout {
        id: body
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spaceSm
        spacing: Theme.spaceMd

        Text {
            id: time
            Layout.alignment: Qt.AlignTop
            Layout.preferredWidth: 44
            // On one baseline with the first text beside it, which sits lower while the buttons are taller.
            readonly property Text beside: speaker.visible ? speaker : original
            Layout.topMargin: Math.round(words.y + beside.y + beside.baselineOffset - time.baselineOffset)
            textFormat: Text.PlainText
            text: MediaTime.format(line.start)
            horizontalAlignment: Text.AlignRight
            font.family: Theme.fontFamilySmall
            font.pixelSize: Theme.fontCaption
            font.features: { "tnum": 1 }
            color: Theme.textMuted
            Accessible.ignored: true
        }

        ColumnLayout {
            id: words
            Layout.fillWidth: true
            spacing: 2

            Text {
                id: speaker
                Layout.fillWidth: true
                visible: line.speakerName.length > 0 && !line.editing
                textFormat: Text.PlainText
                text: line.speakerName
                font.family: Theme.fontFamilySmall
                font.pixelSize: Theme.fontCaption
                font.weight: Font.DemiBold
                color: Theme.accent
                elide: Text.ElideRight
                Accessible.ignored: true
            }
            Text {
                id: original
                Layout.fillWidth: true
                visible: !line.editing
                textFormat: Text.PlainText
                text: line.original
                wrapMode: Text.WordWrap
                font.family: line.hasResult ? Theme.fontFamilySmall : Theme.fontFamily
                font.pixelSize: line.hasResult ? Theme.fontCaption : Theme.fontBody
                color: line.hasResult ? Theme.textMuted : Theme.text
                Accessible.ignored: true
            }
            Text {
                Layout.fillWidth: true
                visible: !line.editing && line.hasResult && line.result.length > 0
                textFormat: Text.PlainText
                text: line.result
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.text
                Accessible.ignored: true
            }
            StyledComboBox {
                Layout.fillWidth: true
                visible: line.editing && line.speakers.length > 1
                accessibleName: "Who says this line"
                model: line.speakers
                value: line.draftSpeaker
                Keys.onShortcutOverride: event => event.accepted = line._isEditKey(event)
                Keys.onPressed: event => { if (line._isEditKey(event)) line._endEdit(event) }
                onActivated: line.drafted(originalBox.text, resultBox.text, currentValue)
            }
            EditBox {
                id: originalBox
                visible: line.editing
                Accessible.name: "Original text"
                onTextChanged: if (activeFocus) line.drafted(originalBox.text, resultBox.text, line.draftSpeaker)
            }
            EditBox {
                id: resultBox
                visible: line.editing && line.hasResult
                Accessible.name: "New text"
                onTextChanged: if (activeFocus) line.drafted(originalBox.text, resultBox.text, line.draftSpeaker)
            }
            RowLayout {
                visible: line.editing
                spacing: Theme.spaceSm
                AppButton { kind: "primary"; compact: true; text: "Save"; toolTipText: "Ctrl+Enter"; onClicked: line.editSaved() }
                AppButton { compact: true; text: "Cancel"; toolTipText: "Esc"; onClicked: line.editDropped() }
            }
        }

        // Kept in the layout while hidden, so the text doesn't move as the pointer passes.
        Row {
            Layout.alignment: Qt.AlignTop
            spacing: 2
            visible: line.editable && !line.editing
            opacity: hover.hovered || line.focused ? 1 : 0
            AppButton {
                kind: "ghost"
                compact: true
                iconName: "edit"
                toolTipText: "Edit this line (Enter)"
                focusPolicy: Qt.NoFocus
                onClicked: line.editRequested()
            }
            AppButton {
                kind: "ghost"
                compact: true
                visible: line.speaks
                iconName: "refresh"
                toolTipText: "Say this line again (R)"
                focusPolicy: Qt.NoFocus
                onClicked: line.sayAgainRequested()
            }
        }
        Icon {
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 4
            visible: line.edited && !line.editing
            name: "edit"
            size: Theme.iconXs
            color: Theme.accent
            Accessible.role: Accessible.StaticText
            Accessible.name: "Edited"
        }
    }

    component EditBox: TextArea {
        id: box
        Layout.fillWidth: true
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.PlainText
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontBody
        color: Theme.text
        selectByMouse: true
        leftPadding: 10
        rightPadding: 10
        topPadding: 6
        bottomPadding: 6
        background: Rectangle {
            radius: Theme.radius
            color: Theme.surface
            border.width: box.activeFocus ? 2 : 1
            border.color: box.activeFocus ? Theme.focusRing : Theme.inputBorder
        }
        Keys.onShortcutOverride: event => event.accepted = line._isEditKey(event)
        Keys.onPressed: event => {
            if (line._isEditKey(event)) {
                line._endEdit(event)
            } else if (event.key === Qt.Key_Tab) {
                box.nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                event.accepted = true
            }
        }
    }
}
