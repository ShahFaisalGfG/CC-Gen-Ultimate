// qmllint disable unqualified
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtMultimedia
import "../components"

// The user's saved voices and the stock voices, each with a Play button. A new voice comes from the
// microphone, a recording, or a speaker of a project (saveSpeaker, called from the project's page).
Item {
    id: page

    property string _playingKey: ""
    property string _language: "en"

    onVisibleChanged: if (!page.visible) sound.stop()

    function saveSpeaker(projectId, source, speaker, name) {
        saveDialog.speaker = { project: projectId, source: source, id: speaker }
        saveDialog.fileUrl = ""
        saveDialog.name = name
        saveDialog.open()
    }
    function _saveFile(url) {
        saveDialog.speaker = null
        saveDialog.fileUrl = url
        saveDialog.name = ""
        saveDialog.open()
    }
    function _toggle(key) {
        if (page._playingKey === key) sound.stop()
        else voicesController.play(key)
    }

    MediaPlayer {
        id: sound
        audioOutput: AudioOutput {}
        // Letting go of the file lets Windows rename or delete the voice.
        onPlaybackStateChanged: if (sound.playbackState === MediaPlayer.StoppedState) {
            page._playingKey = ""
            sound.source = ""
        }
    }
    Connections {
        target: voicesController
        function onPlayRequested(key, url) {
            sound.stop()
            sound.source = url
            sound.play()
            page._playingKey = key
        }
        // The name and the recording are still there for another try.
        function onSaveFailed() { saveDialog.open() }
        function onRecordingChanged() {
            if (recordDialog.finishing && voicesController.recordingUrl) {
                recordDialog.finishing = false
                recordDialog.close()
                page._saveFile(voicesController.recordingUrl)
            }
        }
    }

    FileDialog {
        id: recordingPicker
        title: "Choose a recording of the voice"
        nameFilters: [
            "Video and audio (" + voicesController.acceptedExtensions.map(ext => "*." + ext).join(" ") + ")",
            "All files (*)"
        ]
        onAccepted: page._saveFile(selectedFile.toString())
    }

    AppDialog {
        id: recordDialog
        property bool finishing: false
        parent: Overlay.overlay
        title: "Record a voice"
        width: Math.min(480, page.width - 48)
        standardButtons: Dialog.Cancel
        onOpened: recordDialog.finishing = false
        onRejected: { recordDialog.finishing = false; voicesController.discardRecording() }
        ColumnLayout {
            anchors.fill: parent
            spacing: Theme.spaceLg
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: "Read anything aloud for 10 to 15 seconds in a quiet room."
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.text
            }
            RowLayout {
                spacing: Theme.spaceMd
                AppButton {
                    kind: "primary"
                    iconName: voicesController.recording ? "stop" : "mic"
                    text: voicesController.recording ? "Finish" : "Record"
                    onClicked: {
                        if (voicesController.recording) {
                            recordDialog.finishing = true
                            voicesController.stopRecording()
                        } else voicesController.startRecording()
                    }
                }
                Text {
                    visible: voicesController.recording
                    textFormat: Text.PlainText
                    text: voicesController.recordedSeconds + " s"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontBody
                    font.features: { "tnum": 1 }
                    color: voicesController.recordedSeconds >= 10 ? Theme.success : Theme.textMuted
                }
            }
        }
    }

    AppDialog {
        id: saveDialog
        property var speaker: null
        property string fileUrl: ""
        property alias name: voiceName.text
        parent: Overlay.overlay
        title: "Save this voice"
        // The window's width: a project opens this dialog while the Voices page is hidden and has none.
        width: Math.min(460, (parent ? parent.width : 508) - 48)
        standardButtons: Dialog.Cancel
        actionText: "Save"
        actionEnabled: permission.checked && voiceName.text.trim().length > 0 && voiceName.errorText.length === 0
            && !voicesController.busy
        onRejected: voicesController.discardRecording()
        onActionTriggered: {
            if (saveDialog.speaker)
                voicesController.saveSpeaker(saveDialog.speaker.project, saveDialog.speaker.source,
                                             saveDialog.speaker.id, voiceName.text, true)
            else voicesController.saveFromFile(saveDialog.fileUrl, voiceName.text, true)
        }
        onOpened: { permission.checked = false; voiceName.selectInput() }
        ColumnLayout {
            anchors.fill: parent
            spacing: Theme.spaceMd
            StyledTextField {
                id: voiceName
                Layout.fillWidth: true
                label: "Name"
                errorText: text.trim().length > 0 ? voicesController.nameProblem(text, "") : ""
            }
            FormRow {
                label: "I have permission to use this voice"
                labelWidth: 300
                AppSwitch { id: permission; accessibleName: "I have permission to use this voice" }
            }
        }
    }

    AppDialog {
        id: renameDialog
        property string key: ""
        property string name: ""
        parent: Overlay.overlay
        title: "Rename the voice"
        width: Math.min(420, page.width - 48)
        standardButtons: Dialog.Cancel
        actionText: "Save"
        actionEnabled: newName.text.trim().length > 0 && newName.errorText.length === 0
        onOpened: { newName.text = renameDialog.name; newName.selectInput() }
        onActionTriggered: voicesController.rename(renameDialog.key, newName.text)
        StyledTextField {
            id: newName
            anchors.left: parent.left
            anchors.right: parent.right
            accessibleName: "Name"
            errorText: text.trim().length > 0 ? voicesController.nameProblem(text, renameDialog.key) : ""
        }
    }

    AppDialog {
        id: removeDialog
        property string key: ""
        property string name: ""
        parent: Overlay.overlay
        title: "Remove " + removeDialog.name + "?"
        width: Math.min(440, page.width - 48)
        standardButtons: Dialog.Cancel
        actionText: "Remove"
        actionKind: "danger"
        onActionTriggered: { sound.stop(); voicesController.remove(removeDialog.key) }
        DialogText { text: "Its recording is deleted. Finished files stay as they are." }
    }

    Flickable {
        id: scroll
        anchors.fill: parent
        contentHeight: column.implicitHeight + 2 * Theme.spaceXl
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: AppScrollBar {}
        FocusScroll { flickable: scroll }

        ColumnLayout {
            id: column
            x: Math.max(Theme.spaceXl, (scroll.width - width) / 2)
            y: Theme.spaceXl
            width: Math.min(880, scroll.width - 2 * Theme.spaceXl)
            spacing: Theme.spaceSm

            Heading { text: "My voices" }
            RowLayout {
                spacing: Theme.spaceSm
                AppButton { kind: "primary"; iconName: "mic"; text: "Record"; enabled: !voicesController.busy; onClicked: recordDialog.open() }
                AppButton { iconName: "add"; text: "From a file"; enabled: !voicesController.busy; onClicked: recordingPicker.open() }
                Spinner { visible: voicesController.saving; running: voicesController.saving }
                Text {
                    visible: voicesController.saving
                    textFormat: Text.PlainText
                    text: voicesController.stage
                    font.family: Theme.fontFamilySmall
                    font.pixelSize: Theme.fontCaption
                    color: Theme.textMuted
                }
                AppButton { visible: voicesController.saving; compact: true; text: "Stop"; onClicked: voicesController.cancel() }
            }
            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.spaceSm
                visible: voicesController.savedVoices.length === 0
                textFormat: Text.PlainText
                text: "Save a voice once, then use it in any project."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.textMuted
                wrapMode: Text.WordWrap
            }
            Repeater {
                model: voicesController.savedVoices
                delegate: VoiceItem {
                    required property var modelData
                    Layout.fillWidth: true
                    own: true
                    name: modelData.name
                    detail: modelData.language + Theme.dot + Math.round(modelData.seconds) + " s"
                    playing: page._playingKey === modelData.key
                    onPlayRequested: page._toggle(modelData.key)
                    onRenameRequested: { renameDialog.key = modelData.key; renameDialog.name = modelData.name; renameDialog.open() }
                    onRemoveRequested: { removeDialog.key = modelData.key; removeDialog.name = modelData.name; removeDialog.open() }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.spaceXl
                Heading { Layout.fillWidth: true; text: "Stock voices" }
                StyledComboBox {
                    Layout.preferredWidth: 200
                    accessibleName: "Language of the stock voices"
                    model: prefsController.targetOptions
                    value: page._language
                    onActivated: page._language = currentValue
                }
            }
            Repeater {
                id: stock
                model: voicesController.stockVoices(page._language)
                delegate: VoiceItem {
                    required property var modelData
                    Layout.fillWidth: true
                    name: modelData.name
                    detail: modelData.detail
                    useText: modelData.useText
                    anyUse: modelData.use === "any"
                    playing: page._playingKey === modelData.key
                    preparing: voicesController.busyKey === modelData.key
                    onPlayRequested: page._toggle(modelData.key)
                    onLicenceRequested: Qt.openUrlExternally(modelData.licenceUrl)
                }
            }
            Text {
                Layout.fillWidth: true
                visible: stock.count === 0
                textFormat: Text.PlainText
                text: "No stock voice speaks this language. Voice cloning does."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.textMuted
                wrapMode: Text.WordWrap
            }
        }
    }

    component Heading: Text {
        textFormat: Text.PlainText
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSubtitle
        font.weight: Font.DemiBold
        color: Theme.text
        Accessible.role: Accessible.Heading
        Accessible.name: text
    }
}
