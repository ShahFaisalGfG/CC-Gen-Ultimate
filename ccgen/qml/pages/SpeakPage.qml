// qmllint disable unqualified
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtMultimedia
import "../components"

// Voices > Speak: a text, who speaks it, and what was spoken. The sentences come in one by one and can
// be heard while the rest is made; once all are there they play as one, and are saved as WAV or MP3.
Item {
    id: page

    property int margin: Theme.spaceXl
    readonly property var _needs: page.visible ? speakController.needs(prefsController.settings) : ({})
    readonly property bool _hasText: /[^\s]/.test(speakController.text)
    readonly property bool _ready: page._hasText && speakController.voice.length > 0 && page._needs.licence === ""
        && !page._needs.silent
    // What plays: the whole speech, or one sentence while the whole isn't there yet.
    property int _single: -1

    onVisibleChanged: if (!page.visible) page._release()

    // Letting go of the file lets Windows replace it.
    function _release() {
        sound.stop()
        sound.source = ""
        page._single = -1
    }
    // Speak the text, when it can be: the button, and the window's Ctrl+Enter.
    function start() {
        if (!page._ready || speakController.busy) return
        page._release()
        speakController.speak(prefsController.settings)
    }
    function _toggleAll() {
        if (sound.playbackState === MediaPlayer.PlayingState) { sound.pause(); return }
        page._load()
        sound.play()
    }
    function _load() {
        if (sound.source.toString() !== speakController.soundUrl) {
            page._single = -1
            sound.source = speakController.soundUrl
        }
    }
    function _playSentence(number, sentence) {
        if (page._playing(number, sentence)) {
            sound.pause()
        } else if (speakController.soundUrl.length > 0) {
            page._load()
            sound.position = Math.round(sentence.start * 1000)
            sound.play()
        } else {
            sound.stop()
            sound.source = sentence.url
            page._single = number
            sound.play()
        }
    }
    function _playing(number, sentence) {
        if (sound.playbackState !== MediaPlayer.PlayingState) return false
        if (page._single >= 0) return page._single === number
        var at = sound.position / 1000
        return at >= sentence.start && at < sentence.start + sentence.seconds
    }

    MediaPlayer {
        id: sound
        audioOutput: AudioOutput {}
        onMediaStatusChanged: if (sound.mediaStatus === MediaPlayer.EndOfMedia) page._single = -1
    }
    Connections {
        target: speakController
        // Nothing holds the files of a text that is spoken again.
        function onBusyChanged() { if (speakController.busy && page._single < 0) sound.source = "" }
    }

    FileDialog {
        id: saveDialog
        title: "Save the speech"
        fileMode: FileDialog.SaveFile
        nameFilters: ["MP3 (*.mp3)", "WAV (*.wav)"]
        onAccepted: speakController.exportTo(selectedFile.toString())
    }

    AppDialog {
        id: clearDialog
        parent: Overlay.overlay
        title: "Clear the text?"
        width: Math.min(420, page.width - 48)
        standardButtons: Dialog.Cancel
        actionText: "Clear"
        actionKind: "danger"
        onActionTriggered: { page._release(); speakController.clear() }
        DialogText { text: "The text and what was spoken of it are deleted. Files you saved stay." }
    }

    ListView {
        id: list
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: AppScrollBar {}
        FocusScroll { flickable: list }
        // By count, so a sentence that comes in updates its row and nothing jumps.
        model: speakController.sentences.length
        footer: Item { implicitHeight: page.margin }

        // The form lies above the first row, so its top moves as it grows. What is seen of it stays put.
        property real _top: 0
        onOriginYChanged: {
            var moved = list.originY - list._top
            list._top = list.originY
            if (list.contentY <= 0) list.contentY += moved
        }

        readonly property real columnWidth: Math.min(880, list.width - 2 * page.margin)
        readonly property real columnX: (list.width - list.columnWidth) / 2

        header: Item {
            width: list.width
            implicitHeight: form.implicitHeight + Theme.spaceMd

            ColumnLayout {
                id: form
                x: list.columnX
                width: list.columnWidth
                spacing: Theme.spaceMd

                GridLayout {
                    Layout.fillWidth: true
                    columns: form.width >= 480 ? 2 : 1
                    columnSpacing: Theme.spaceSm
                    rowSpacing: Theme.spaceSm
                    StyledComboBox {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        accessibleName: "Voice"
                        placeholderText: "No voice speaks this language yet"
                        enabled: !speakController.busy
                        model: speakController.voiceOptions
                        value: speakController.voice
                        onActivated: speakController.setVoice(currentValue)
                    }
                    StyledComboBox {
                        Layout.fillWidth: parent.columns === 1
                        Layout.preferredWidth: 200
                        accessibleName: "Language"
                        enabled: !speakController.busy
                        model: prefsController.targetOptions
                        value: speakController.language
                        onActivated: speakController.setLanguage(currentValue)
                    }
                }
                StyledTextArea {
                    id: box
                    Layout.fillWidth: true
                    accessibleName: "Text to speak"
                    placeholderText: "Write or paste what the voice should say"
                    input.enabled: !speakController.busy
                    onEdited: speakController.setText(box.text)
                    Component.onCompleted: box.text = speakController.text
                    Connections {
                        target: speakController
                        // Cleared, not typed.
                        function onDraftChanged() { if (box.text !== speakController.text) box.text = speakController.text }
                    }
                }

                LicenceBanner {
                    model: page._needs.licence || ""
                    onOpenVoiceChosen: prefsController.saveSettings({ "dubbing.mode": "zonos" })
                }
                Note {
                    warns: true
                    text: speakController.voice.length === 0 ? "No stock voice speaks this language. Record a voice under My voices."
                        : page._needs.silent ? "The voice engine chosen in Settings doesn't speak this language."
                        : page._hasText ? speakController.problem : ""
                }
                Note {
                    text: page._ready && page._needs.download && !speakController.busy
                        ? "Downloads once: " + page._needs.download + "." : ""
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.spaceSm
                    AppButton {
                        visible: !speakController.busy
                        kind: "primary"
                        iconName: "speaker"
                        text: "Speak"
                        toolTipText: "Ctrl+Enter"
                        enabled: page._ready
                        onClicked: page.start()
                    }
                    AppButton {
                        visible: speakController.busy
                        iconName: "stop"
                        text: "Stop"
                        toolTipText: "Finished sentences stay"
                        onClicked: speakController.stop()
                    }
                    Spinner { visible: speakController.busy; running: speakController.busy }
                    Text {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        text: speakController.busy ? speakController.stage : ""
                        font.family: Theme.fontFamilySmall
                        font.pixelSize: Theme.fontCaption
                        color: Theme.textMuted
                        elide: Text.ElideRight
                    }
                    AppButton {
                        visible: page._hasText || speakController.sentences.length > 0
                        kind: "ghost"
                        text: "Clear"
                        enabled: !speakController.busy && !speakController.exporting
                        onClicked: clearDialog.open()
                    }
                }
                ProgressBar {
                    Layout.fillWidth: true
                    visible: speakController.busy
                    value: speakController.progress
                    Accessible.role: Accessible.ProgressBar
                    Accessible.name: "Speaking"
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: speakController.soundUrl.length > 0
                    spacing: Theme.spaceSm
                    AppButton {
                        readonly property bool plays: sound.playbackState === MediaPlayer.PlayingState
                        round: true
                        iconName: plays ? "pause" : "play"
                        toolTipText: plays ? "Pause" : "Play all of it"
                        onClicked: page._toggleAll()
                    }
                    SeekBar {
                        Layout.fillWidth: true
                        readonly property var last: speakController.sentences[speakController.sentences.length - 1]
                        position: page._single < 0 ? sound.position : 0
                        duration: last ? Math.round((last.start + last.seconds) * 1000) : 0
                        onSeek: ms => { page._load(); sound.position = ms }
                    }
                    AppButton {
                        iconName: "save"
                        text: speakController.exporting ? "Saving..." : "Save"
                        toolTipText: "Save as MP3 or WAV"
                        enabled: !speakController.exporting
                        onClicked: {
                            saveDialog.currentFile = saveDialog.currentFolder + "/" + encodeURIComponent(speakController.fileName) + ".mp3"
                            saveDialog.open()
                        }
                    }
                }
                Repeater {
                    model: speakController.warnings
                    delegate: WarningNotice {
                        required property string modelData
                        Layout.fillWidth: true
                        text: modelData
                    }
                }
                Note { text: speakController.useNote }
                Note {
                    text: speakController.changed && !speakController.busy && speakController.sentences.length > 0
                        ? "Below is what was spoken before your change." : ""
                }
            }
        }

        delegate: Item {
            id: row
            required property int index
            readonly property var sentence: speakController.sentences[row.index] ?? ({ text: "", url: "", start: 0, seconds: 0, unclear: false })
            readonly property bool plays: page._playing(row.index, row.sentence)

            width: list.width
            implicitHeight: Math.max(44, words.implicitHeight + 2 * Theme.spaceSm)
            Accessible.role: Accessible.ListItem
            Accessible.name: row.sentence.text + (row.sentence.unclear ? ", may be unclear" : "")

            RowBackground {
                x: list.columnX
                width: list.columnWidth
                height: parent.height
                hovered: hover.hovered
                selected: row.plays
            }
            HoverHandler { id: hover }

            RowLayout {
                x: list.columnX + Theme.spaceSm
                width: list.columnWidth - 2 * Theme.spaceSm
                height: parent.height
                spacing: Theme.spaceSm

                AppButton {
                    kind: "ghost"
                    round: true
                    compact: true
                    iconName: row.plays ? "pause" : "play"
                    enabled: row.sentence.url.length > 0
                    toolTipText: row.plays ? "Pause" : "Play from here"
                    onClicked: page._playSentence(row.index, row.sentence)
                }
                Text {
                    id: words
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: row.sentence.text
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontBody
                    color: row.sentence.url.length > 0 ? Theme.text : Theme.textMuted
                    Accessible.ignored: true
                }
                Icon {
                    visible: row.sentence.unclear
                    name: "warning"
                    size: Theme.iconMd
                    color: Theme.warning
                    HoverHandler { id: unclearHover }
                    ToolTip.visible: unclearHover.hovered
                    ToolTip.text: "May be hard to understand"
                }
                AppButton {
                    kind: "ghost"
                    round: true
                    compact: true
                    iconName: "refresh"
                    toolTipText: "Say it again"
                    // Kept in the layout, so the text doesn't move as the pointer passes.
                    opacity: hover.hovered || activeFocus || row.sentence.unclear ? 1 : 0
                    enabled: row.sentence.url.length > 0 && !speakController.busy && !speakController.changed && page._ready
                    onClicked: { page._release(); speakController.sayAgain(row.index, prefsController.settings) }
                }
            }
        }
    }

    // A line under the text; hidden while it is empty.
    component Note: Text {
        property bool warns: false
        Layout.fillWidth: true
        visible: text.length > 0
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamilySmall
        font.pixelSize: Theme.fontCaption
        color: warns ? Theme.warning : Theme.textMuted
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }
}
