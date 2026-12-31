// qmllint disable unqualified
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtMultimedia
import "../components"

// Recording a voice, one sentence at a time: who and in which language, a moment of quiet to hear
// the room, the sentences, and the clone beside the recording. The last step also opens for a voice
// that came from a file (compare). The consent to use a voice outside the app is read here too
// (askConsent). It covers the Voices page while `active`.
Item {
    id: page

    // The form is open; the steps after it are readingController's.
    property bool _setup: false
    readonly property string step: readingController.step
    readonly property bool active: page._setup || page.step !== ""
    readonly property bool consenting: readingController.consent.text !== undefined
    property string _language: "en"
    property bool _best: true
    // Urdu and other texts that people also read in Latin letters.
    property bool _roman: false

    // The consent was asked for because the voice is to be exported.
    property bool _exporting: false

    signal removeRequested(string key, string name)
    signal exportRequested(string key)

    function start() {
        voiceName.text = ""
        permission.checked = false
        page._loadMicrophones()
        page._setup = true
        voiceName.selectInput()
    }
    function askConsent(key, name) {
        page._exporting = true
        page._loadMicrophones()
        readingController.askConsent(key, name, microphone.currentIndex >= 0 ? microphone.currentValue : "")
    }
    function _leaveConsent() {
        page._exporting = false
        if (!readingController.leaveConsent()) page.leave()
    }
    function leave() {
        page._exporting = false
        sound.stop()
        page._setup = false
        readingController.close()
    }
    function _loadMicrophones() {
        microphone.model = readingController.microphoneOptions()
        if (microphone.count > 0 && microphone.currentIndex < 0) microphone.currentIndex = 0
    }
    function _play(url) {
        var again = sound.source.toString() === url && sound.playbackState === MediaPlayer.PlayingState
        sound.stop()
        if (again) return
        sound.source = url
        sound.play()
    }

    onVisibleChanged: {
        if (!page.visible) sound.stop()
        readingController.setShown(page.visible)
    }

    MediaPlayer {
        id: sound
        audioOutput: AudioOutput {}
        // Letting go of the file lets Windows replace or delete it.
        onPlaybackStateChanged: if (sound.playbackState === MediaPlayer.StoppedState) sound.source = ""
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
            width: Math.min(720, scroll.width - 2 * Theme.spaceXl)
            spacing: Theme.spaceLg

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceSm
                AppButton {
                    kind: "ghost"
                    iconName: "back"
                    toolTipText: page.step === "compare" ? "Back to Voices" : page.consenting ? "Back" : "Stop and go back to Voices"
                    onClicked: page.consenting ? page._leaveConsent()
                        : page.step === "room" || page.step === "read" ? leaveDialog.open() : page.leave()
                }
                Text {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: page.step === "" ? "Record a voice" : readingController.name
                    font.family: Theme.fontFamilyDisplay
                    font.pixelSize: Theme.fontTitle
                    font.weight: Font.DemiBold
                    color: Theme.text
                    elide: Text.ElideRight
                    Accessible.role: Accessible.Heading
                    Accessible.name: text
                }
            }

            // ── Who, in which language, and how much ─────────────────────────
            ColumnLayout {
                visible: page.step === ""
                Layout.fillWidth: true
                spacing: Theme.spaceMd

                StyledTextField {
                    id: voiceName
                    Layout.fillWidth: true
                    label: "Name"
                    errorText: text.trim().length > 0 ? voicesController.nameProblem(text, "") : ""
                }
                FormRow {
                    label: "Language you read in"
                    StyledComboBox {
                        Layout.fillWidth: true
                        accessibleName: "Language you read in"
                        model: prefsController.targetOptions
                        value: page._language
                        onActivated: page._language = currentValue
                    }
                }
                FormRow {
                    label: "Microphone"
                    StyledComboBox {
                        id: microphone
                        Layout.fillWidth: true
                        accessibleName: "Microphone"
                        placeholderText: "No microphone was found"
                    }
                    AppButton {
                        kind: "ghost"
                        iconName: "refresh"
                        toolTipText: "Look for microphones again"
                        onClicked: page._loadMicrophones()
                    }
                }
                FormRow {
                    label: "Length"
                    hint: page._best ? "About two minutes, for the best clone." : "Under a minute, for a first try."
                    SegmentedChoice {
                        accessibleName: "Length"
                        options: [{ label: "Quick, 3 sentences", code: "quick" }, { label: "Best, 10 sentences", code: "best" }]
                        value: page._best ? "best" : "quick"
                        onActivated: code => page._best = code === "best"
                    }
                    Item { Layout.fillWidth: true }
                }
                FormRow {
                    label: "It is my voice, or I have permission to use it"
                    labelWidth: 340
                    AppSwitch { id: permission; accessibleName: "It is my voice, or I have permission to use it" }
                }
                AppButton {
                    kind: "primary"
                    text: "Start"
                    iconName: "mic"
                    enabled: permission.checked && voiceName.text.trim().length > 0 && voiceName.errorText.length === 0
                        && microphone.currentIndex >= 0
                    onClicked: {
                        page._setup = false
                        readingController.begin(page._language, page._best, microphone.currentValue, voiceName.text)
                    }
                }
            }

            // ── The room ─────────────────────────────────────────────────────
            ColumnLayout {
                visible: page.step === "room"
                Layout.fillWidth: true
                Layout.topMargin: Theme.spaceXl
                spacing: Theme.spaceLg

                Big { text: readingController.roomProblem.length > 0 ? readingController.roomProblem : "Stay quiet for a moment" }
                LevelBar { Layout.alignment: Qt.AlignHCenter }
                RowLayout {
                    visible: readingController.roomProblem.length > 0
                    Layout.alignment: Qt.AlignHCenter
                    spacing: Theme.spaceSm
                    AppButton { kind: "primary"; text: "Listen again"; onClicked: readingController.measureRoom() }
                    AppButton { text: "Record anyway"; onClicked: readingController.startReading() }
                }
            }

            // ── The sentences ────────────────────────────────────────────────
            ColumnLayout {
                id: reading
                visible: page.step === "read"
                Layout.fillWidth: true
                spacing: Theme.spaceLg

                readonly property var now: readingController.sentence
                readonly property bool more: readingController.current >= 0
                readonly property bool hasRoman: reading.more && reading.now.roman.length > 0

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.spaceXs
                    Repeater {
                        model: readingController.sentences
                        delegate: SentenceDot {}
                    }
                    Item { Layout.fillWidth: true }
                    ScriptChoice { visible: reading.hasRoman }
                }

                Big {
                    Layout.topMargin: Theme.spaceXl
                    Layout.minimumHeight: 150
                    verticalAlignment: Text.AlignVCenter
                    visible: reading.more
                    text: !reading.more ? "" : page._roman && reading.hasRoman ? reading.now.roman : reading.now.text
                }
                LevelBar { Layout.alignment: Qt.AlignHCenter; visible: reading.more }
                RecordButton { visible: reading.more }
                Advice {
                    problem: reading.more ? reading.now.problem : ""
                    hint: reading.more && readingController.goodCount === 0 ? "Press Record, then read the sentence in your usual voice." : ""
                }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    visible: reading.more && !readingController.recording
                    spacing: Theme.spaceSm
                    AppButton {
                        visible: reading.more && reading.now.doubtful
                        text: "Keep it anyway"
                        toolTipText: "Use this when you did read the sentence as written"
                        onClicked: readingController.keepAnyway()
                    }
                    AppButton {
                        visible: readingController.enough
                        kind: "ghost"
                        text: "Finish with " + readingController.goodCount + " sentences"
                        onClicked: readingController.finish()
                    }
                }

                Working { visible: !reading.more && readingController.failure.length === 0 }
                WarningNotice {
                    Layout.fillWidth: true
                    visible: readingController.failure.length > 0
                    text: readingController.failure
                    AppButton { compact: true; text: "Try again"; onClicked: readingController.retry() }
                }
            }

            // ── Consent to use the voice outside the app ─────────────────────
            ColumnLayout {
                id: consent
                visible: page.step === "consent"
                Layout.fillWidth: true
                spacing: Theme.spaceLg

                readonly property var now: readingController.consent
                readonly property bool hasRoman: (consent.now.roman || "").length > 0
                readonly property bool asking: !readingController.agreed
                readonly property bool checking: readingController.busy

                Text {
                    Layout.fillWidth: true
                    visible: consent.asking
                    textFormat: Text.PlainText
                    text: "To use this voice in a file or another program, the person whose voice it is reads this aloud."
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontBody
                    color: Theme.textMuted
                }
                RowLayout {
                    visible: consent.asking
                    spacing: Theme.spaceSm
                    StyledComboBox {
                        Layout.preferredWidth: 200
                        accessibleName: "Language of the sentence"
                        enabled: !consent.checking && !readingController.recording
                        model: prefsController.targetOptions
                        value: consent.now.language || "en"
                        onActivated: readingController.setConsentLanguage(currentValue)
                    }
                    ScriptChoice { visible: consent.hasRoman }
                }
                Big {
                    Layout.topMargin: Theme.spaceMd
                    visible: consent.asking
                    text: (page._roman && consent.hasRoman ? consent.now.roman : consent.now.text) || ""
                }
                LevelBar { Layout.alignment: Qt.AlignHCenter; visible: consent.asking && !consent.checking }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    visible: consent.asking && !consent.checking
                    spacing: Theme.spaceSm
                    RecordButton {}
                    AppButton {
                        visible: !readingController.recording
                        iconName: "add"
                        text: "From a file"
                        toolTipText: "Use a recording of this sentence that its reader sent you"
                        onClicked: consentPicker.open()
                    }
                }
                Advice { problem: consent.asking && !consent.checking ? consent.now.problem || "" : "" }
                Working { visible: consent.asking && consent.checking }
                Big {
                    Layout.topMargin: Theme.spaceXl
                    visible: !consent.asking
                    text: readingController.name + " can now be used outside CC-Gen-Ultimate"
                }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    visible: !consent.asking
                    spacing: Theme.spaceSm
                    AppButton {
                        visible: page._exporting
                        kind: "primary"
                        iconName: "save"
                        text: "Export"
                        onClicked: { var key = readingController.voice; page._leaveConsent(); page.exportRequested(key) }
                    }
                    AppButton { kind: page._exporting ? "ghost" : "primary"; text: "Done"; onClicked: page._leaveConsent() }
                }
            }

            // ── The clone beside the recording ───────────────────────────────
            ColumnLayout {
                id: compare
                visible: page.step === "compare"
                Layout.fillWidth: true
                spacing: Theme.spaceMd

                readonly property var needs: compare.visible ? readingController.cloneNeeds(prefsController.settings) : ({})
                readonly property bool ready: compare.needs.licence === "" && !compare.needs.silent
                // Nothing to accept or download: the clone speaks without being asked.
                function speakIfReady() {
                    if (compare.visible && compare.ready && compare.needs.download === "" && !readingController.busy
                            && readingController.cloneUrl.length === 0)
                        readingController.speakClone(prefsController.settings)
                }
                onVisibleChanged: Qt.callLater(compare.speakIfReady)

                Repeater {
                    model: readingController.notes
                    delegate: WarningNotice {
                        required property string modelData
                        Layout.fillWidth: true
                        text: modelData
                    }
                }
                SoundRow {
                    name: "The recording"
                    detail: "What cloning learns the voice from"
                    url: compare.visible ? voicesController.sampleUrl(readingController.voice) : ""
                }
                SoundRow {
                    name: "The clone"
                    detail: readingController.speaking ? readingController.stage : readingController.cloneText
                    url: readingController.cloneUrl
                    preparing: readingController.speaking
                }
                LicenceBanner {
                    model: compare.needs.licence || ""
                    onOpenVoiceChosen: prefsController.saveSettings({ "dubbing.mode": "zonos" })
                }
                Text {
                    Layout.fillWidth: true
                    visible: text.length > 0
                    textFormat: Text.PlainText
                    text: compare.needs.silent ? "The voice engine chosen in Settings doesn't speak this language."
                        : readingController.cloneUnclear ? "The clone didn't speak clearly. Try again, or read the least clear sentences again."
                        : compare.ready && compare.needs.download && !readingController.speaking && !readingController.cloneUrl
                            ? "Downloads once: " + compare.needs.download + "." : ""
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamilySmall
                    font.pixelSize: Theme.fontCaption
                    color: Theme.textMuted
                }
                RowLayout {
                    spacing: Theme.spaceSm
                    AppButton {
                        visible: compare.ready && !readingController.speaking
                        iconName: "speaker"
                        text: readingController.cloneUrl ? "Say it again" : "Hear the clone"
                        enabled: !readingController.busy
                        onClicked: { sound.stop(); readingController.speakClone(prefsController.settings) }
                    }
                    AppButton { visible: readingController.speaking; text: "Stop"; onClicked: readingController.stop() }
                    AppButton {
                        visible: readingController.canImprove
                        iconName: "mic"
                        text: "Read the least clear sentences again"
                        enabled: !readingController.busy
                        onClicked: { sound.stop(); readingController.readWeakest() }
                    }
                }
                RowLayout {
                    Layout.topMargin: Theme.spaceMd
                    spacing: Theme.spaceSm
                    AppButton { kind: "primary"; text: "Keep it"; onClicked: page.leave() }
                    AppButton {
                        visible: !readingController.agreed
                        text: "Allow use outside CC-Gen-Ultimate"
                        toolTipText: "The person reads one sentence. Then the voice can be exported and used by other programs"
                        onClicked: { sound.stop(); readingController.askConsent(readingController.voice, readingController.name, "") }
                    }
                    AppButton {
                        kind: "ghost"
                        text: "Remove this voice"
                        onClicked: { sound.stop(); page.removeRequested(readingController.voice, readingController.name) }
                    }
                }
            }
        }
    }

    Shortcut {
        sequence: "Space"
        // A focused button takes Space for itself, Record included.
        enabled: page.visible && (page.step === "read" || page.step === "consent") && !leaveDialog.opened && !(page.Window.activeFocusItem instanceof AbstractButton)
        onActivated: readingController.toggleRecording()
    }

    FileDialog {
        id: consentPicker
        title: "Choose the recording of the sentence"
        nameFilters: [voicesController.recordingFilter, "All files (*)"]
        onAccepted: readingController.consentFromFile(selectedFile.toString())
    }

    AppDialog {
        id: leaveDialog
        parent: Overlay.overlay
        title: "Stop recording this voice?"
        width: Math.min(440, page.width - 48)
        standardButtons: Dialog.Cancel
        actionText: "Stop"
        actionKind: "danger"
        onActionTriggered: page.leave()
        DialogText {
            text: readingController.voice.length > 0 ? "The voice stays as it was saved." : "The sentences read so far are deleted."
        }
    }

    // The text to read, or what to do now, in large letters.
    component Big: Text {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamilyDisplay
        font.pixelSize: 28
        lineHeight: 1.25
        color: Theme.text
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }

    component RecordButton: AppButton {
        Layout.alignment: Qt.AlignHCenter
        kind: "primary"
        iconName: readingController.recording ? "stop" : "mic"
        text: readingController.recording ? "Done" : "Record"
        toolTipText: readingController.recording ? "It also ends by itself when you stop speaking (Space)"
                                                 : "Read the sentence aloud (Space)"
        onClicked: readingController.toggleRecording()
    }

    // What to do now, or what to do better after a recording that wasn't good.
    component Advice: Text {
        id: advice
        property string problem: ""
        property string hint: ""
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        text: readingController.recording ? "Read it aloud. It ends by itself when you stop." : advice.problem || advice.hint
        visible: text.length > 0
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontBody
        color: advice.problem.length > 0 && !readingController.recording ? Theme.warning : Theme.textMuted
    }

    // A check that takes a moment.
    component Working: RowLayout {
        id: working
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: Theme.spaceXl
        spacing: Theme.spaceSm
        Spinner { running: working.visible }
        Text {
            textFormat: Text.PlainText
            text: readingController.stage || "Listening to the last sentence..."
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            color: Theme.text
        }
    }

    // Urdu in its own script or in Latin letters.
    component ScriptChoice: SegmentedChoice {
        compact: true
        accessibleName: "Script"
        options: [{ label: "اردو", code: "script" }, { label: "Roman", code: "roman" }]
        value: page._roman ? "roman" : "script"
        onActivated: code => page._roman = code === "roman"
    }

    // How loud the microphone hears the room or the reader.
    component LevelBar: Rectangle {
        implicitWidth: 260
        implicitHeight: 6
        radius: 3
        color: Theme.border
        Accessible.ignored: true
        Rectangle {
            width: parent.width * readingController.level
            height: parent.height
            radius: parent.radius
            color: readingController.recording ? Theme.accent : Theme.textMuted
            Behavior on width { NumberAnimation { duration: Theme.motionFast } }
        }
    }

    // One sentence of the text: read well, to be read again, being checked, or still to come.
    component SentenceDot: AppButton {
        id: dot
        required property var modelData
        required property int index
        readonly property var _looks: ({
            good: { icon: "check", says: "read well" }, again: { icon: "refresh", says: "to be read again" },
            checking: { icon: "", says: "being checked" }, waiting: { icon: "", says: "still to be read" }
        })
        kind: "ghost"
        compact: true
        round: true
        checked: readingController.current === dot.index
        selectable: true
        iconName: dot._looks[dot.modelData.state].icon
        text: iconName ? "" : String(dot.index + 1)
        enabled: !readingController.recording && dot.modelData.state !== "checking"
        toolTipText: "Sentence " + (dot.index + 1) + ", " + dot._looks[dot.modelData.state].says
        onClicked: readingController.select(dot.index)
    }

    // A sound to play, or the place where one is being made.
    component SoundRow: VoiceItem {
        id: row
        property string url: ""
        Layout.fillWidth: true
        playing: row.url.length > 0 && sound.source.toString() === row.url
        playable: row.url.length > 0
        onPlayRequested: page._play(row.url)
    }
}
