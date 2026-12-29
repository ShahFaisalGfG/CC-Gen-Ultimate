// qmllint disable unqualified
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// One project: its player and choices on the left, its lines on the right, and along the foot what
// is happening and what to do next.
Item {
    id: page

    readonly property var info: projectController.info
    readonly property bool active: projectController.active
    readonly property bool running: page.active && studioController.currentId === projectController.projectId
    readonly property bool multiSpeaker: (page.info.speakers || []).length > 1
    readonly property real footHeight: foot.height
    // The line being edited, and what was typed for it so far.
    property int _editing: -1
    property var _draft: ({ original: "", result: "", speaker: 0 })

    signal backRequested()
    signal voiceSaveRequested(int speaker, string name)

    // Keeps what is being typed: a line's edit, and a speaker's name, which its box hands over when it
    // loses the keyboard. Called before the page is left or its project runs.
    function commit() {
        var row = page._editing
        page._editing = -1
        if (row >= 0) projectController.setLine(row, page._draft.original, page._draft.result, page._draft.speaker)
        page.forceActiveFocus()
    }
    function update() {
        page.commit()
        player.pause()
        projectController.update()
    }
    function _edit(row, line) {
        page.commit()
        if (!projectController.editable) return
        player.pause()
        lines.currentIndex = row
        page._draft = line
        page._editing = row
    }
    readonly property var _speakerChoices: (page.info.speakers || []).map(s => ({ label: s.name, code: s.id }))
    function speakerName(id) {
        var speaker = (page.info.speakers || []).find(s => s.id === id)
        return speaker ? speaker.name : ""
    }

    // What the foot says and its main button does, by how far the project got.
    readonly property var _next: {
        var status = page.info.status
        if (page.info.elsewhere) return { text: "Running in another window or command.", action: "" }
        if (page.active) return { text: page.running ? studioController.stage || "Working..." : "Waiting for the project before it", action: "" }
        if (status === "review") return { text: "Check the text, then have it spoken.", action: "Speak it" }
        if (status === "failed") return { text: page.info.error || "This project failed.", action: "Try again" }
        if (status === "stopped") return { text: "Stopped. What was finished is kept.", action: "Continue" }
        if (status === "new") return { text: "Not started.", action: "Start" }
        if (page.info.changed) return { text: "Your changes aren't in the finished files yet.", action: "Update" }
        return { text: (page.info.warnings || []).join(" ") || "Done.", action: "" }
    }

    // A run that started somewhere else owns the text now.
    onActiveChanged: if (page.active) page._editing = -1

    AppDialog {
        id: renameDialog
        parent: Overlay.overlay
        title: "Rename the project"
        width: Math.min(440, page.width - 48)
        standardButtons: Dialog.Cancel | Dialog.Save
        defaultButton: Dialog.Save
        onOpened: { nameField.text = page.info.name; nameField.selectInput() }
        onAccepted: studioController.renameProject(projectController.projectId, nameField.text)
        StyledTextField { id: nameField; anchors.fill: parent; accessibleName: "Name" }
    }

    AppDialog {
        id: exportDialog
        property var formats: ["srt"]
        property string which: "result"
        parent: Overlay.overlay
        title: "Export subtitles"
        width: Math.min(460, page.width - 48)
        standardButtons: Dialog.Cancel | Dialog.Save
        defaultButton: Dialog.Save
        onOpened: { exportDialog.formats = page.info.options.formats || ["srt"]; exportDialog.which = "result" }
        onAccepted: projectController.exportSubtitles(exportDialog.formats, exportDialog.which === "original")
        ColumnLayout {
            anchors.fill: parent
            spacing: Theme.spaceLg
            SegmentedChoice {
                visible: !!page.info.hasResult
                accessibleName: "Text to export"
                options: [
                    { label: page.info.resultLanguage || "New text", code: "result" },
                    { label: page.info.language || "Original", code: "original" }
                ]
                value: exportDialog.which
                onActivated: code => exportDialog.which = code
            }
            Flow {
                Layout.fillWidth: true
                spacing: Theme.spaceSm
                Repeater {
                    model: ["srt", "vtt", "ass", "sbv", "lrc"]
                    delegate: FormatChip {
                        required property string modelData
                        text: modelData.toUpperCase()
                        checked: exportDialog.formats.indexOf(modelData) >= 0
                        onToggled: {
                            var kept = exportDialog.formats.filter(code => code !== modelData)
                            exportDialog.formats = checked ? kept.concat([modelData]) : kept
                        }
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // ── Head ───────────────────────────────────────────────────────────
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Theme.spaceMd
            Layout.rightMargin: Theme.spaceXl
            spacing: Theme.spaceSm
            AppButton {
                kind: "ghost"
                iconName: "back"
                toolTipText: "Back to Home (Alt+Left)"
                onClicked: page.backRequested()
            }
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: page.info.name || ""
                font.family: Theme.fontFamilyDisplay
                font.pixelSize: Theme.fontTitle
                font.weight: Font.DemiBold
                color: Theme.text
                elide: Text.ElideMiddle
                Accessible.role: Accessible.Heading
                Accessible.name: text
            }
            AppButton {
                kind: "ghost"
                iconName: "edit"
                toolTipText: "Rename"
                enabled: !page.active
                onClicked: renameDialog.open()
            }
            AppButton {
                iconName: "captions"
                text: "Export subtitles"
                enabled: lines.count > 0 && !page.active
                onClicked: exportDialog.open()
            }
            AppButton {
                iconName: "folderOpen"
                text: "Show files"
                visible: (page.info.outputs || []).length > 0
                onClicked: appController.revealFile(page.info.outputs[0])
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

        // ── Player and lines, side by side or stacked ──────────────────────
        SplitView {
            id: split
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: page.width >= 760 ? Qt.Horizontal : Qt.Vertical
            handle: Rectangle {
                implicitWidth: 5
                implicitHeight: 5
                color: SplitHandle.pressed || SplitHandle.hovered ? Theme.accentSoft : "transparent"
                Rectangle {
                    anchors.centerIn: parent
                    width: split.orientation === Qt.Horizontal ? 1 : parent.width
                    height: split.orientation === Qt.Horizontal ? parent.height : 1
                    color: Theme.border
                }
            }

            Flickable {
                id: side
                SplitView.preferredWidth: split.width * 0.46
                SplitView.minimumWidth: 300
                SplitView.preferredHeight: split.height * 0.5
                SplitView.minimumHeight: 180
                contentHeight: sideColumn.implicitHeight + 2 * Theme.spaceLg
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: AppScrollBar {}
                FocusScroll { flickable: side }

                ColumnLayout {
                    id: sideColumn
                    x: Theme.spaceLg
                    y: Theme.spaceLg
                    width: side.width - Theme.spaceLg - Theme.scrollLane
                    spacing: Theme.spaceLg

                    MediaStage {
                        id: player
                        Layout.fillWidth: true
                        Layout.preferredHeight: (page.info.hasVideo ? Math.min(width * 9 / 16, 420) : 140) + 76
                        visible: (page.info.sourceUrl || "") !== "" || (page.info.newUrl || "") !== ""
                        originalUrl: page.info.sourceUrl || ""
                        newUrl: page.info.newUrl || ""
                        hasVideo: !!page.info.hasVideo
                        locked: page.active
                        caption: {
                            var row = lines.playingRow
                            if (row < 0 || !page.info.hasVideo) return ""
                            var item = lines.itemAtIndex(row) as LineItem
                            if (!item) return ""
                            return item.hasResult && (player.playingNew || !page.info.speaks) && item.result ? item.result : item.original
                        }
                    }

                    // Who speaks: names, and a voice of their own.
                    Card {
                        Layout.fillWidth: true
                        title: page.multiSpeaker ? "Speakers" : "Speaker"
                        iconName: "person"
                        visible: (page.info.speakers || []).length > 0
                        Repeater {
                            // By count, so a row keeps the keyboard while its speaker changes.
                            model: (page.info.speakers || []).length
                            delegate: RowLayout {
                                id: speakerRow
                                required property int index
                                readonly property var speaker: (page.info.speakers || [])[speakerRow.index]
                                    || ({ id: -1, name: "", voice: "" })
                                Layout.fillWidth: true
                                spacing: Theme.spaceSm
                                StyledTextField {
                                    Layout.preferredWidth: sideColumn.width < 380 ? 90 : 130
                                    Layout.fillWidth: !page.info.speaks
                                    text: speakerRow.speaker.name
                                    accessibleName: "Name of " + speakerRow.speaker.name
                                    enabled: projectController.editable
                                    onEditingFinished: {
                                        projectController.renameSpeaker(speakerRow.speaker.id, text)
                                        text = Qt.binding(() => speakerRow.speaker.name)
                                    }
                                }
                                StyledComboBox {
                                    Layout.fillWidth: true
                                    visible: !!page.info.speaks
                                    enabled: projectController.editable
                                    accessibleName: "Voice of " + speakerRow.speaker.name
                                    model: voicesController.savedVoices
                                        ? voicesController.choices(page.info.goal, page.info.resultCode, true) : []
                                    value: speakerRow.speaker.voice
                                    onActivated: projectController.setSpeakerVoice(speakerRow.speaker.id, currentValue)
                                }
                                AppButton {
                                    kind: "ghost"
                                    iconName: "save"
                                    toolTipText: "Save this voice to use it again"
                                    enabled: projectController.editable && !voicesController.busy
                                    onClicked: page.voiceSaveRequested(speakerRow.speaker.id, speakerRow.speaker.name)
                                }
                            }
                        }
                    }

                    Disclosure {
                        Layout.fillWidth: true
                        title: "Project options"
                        GoalOptions {
                            Layout.fillWidth: true
                            enabled: !page.active
                            goal: page.info.goal || "captions"
                            options: page.info.options
                            knownLanguage: page.info.languageCode || ""
                            onOptionChanged: (key, value) => projectController.setOption(key, value)
                        }
                        FormRow {
                            label: "Models and speed"
                            hint: "Settings changed since this project was made."
                            visible: !!page.info.settingsDiffer && !page.active
                            AppButton { text: "Use current settings"; onClicked: projectController.useSettings() }
                            Item { Layout.fillWidth: true }
                        }
                    }
                }
            }

            Item {
                SplitView.fillWidth: true
                SplitView.fillHeight: true
                SplitView.minimumWidth: 300
                SplitView.minimumHeight: 160

                ListView {
                    id: lines
                    // The row being said; the list follows it while the player runs.
                    readonly property int playingRow: projectController.lineAt(player.position)
                    anchors.fill: parent
                    anchors.margins: Theme.spaceSm
                    anchors.rightMargin: 0
                    clip: true
                    spacing: 2
                    model: projectController.lines
                    activeFocusOnTab: true
                    keyNavigationEnabled: true
                    boundsBehavior: Flickable.StopAtBounds
                    currentIndex: -1
                    cacheBuffer: 400
                    ScrollBar.vertical: AppScrollBar { id: linesBar }
                    Accessible.role: Accessible.List
                    Accessible.name: "Lines"
                    onPlayingRowChanged: if (playingRow >= 0 && player.playing && page._editing < 0)
                        lines.positionViewAtIndex(playingRow, ListView.Contain)
                    onActiveFocusChanged: if (activeFocus && currentIndex < 0 && count > 0) currentIndex = 0

                    function _current() { return lines.itemAtIndex(lines.currentIndex) as LineItem }
                    Keys.onPressed: event => {
                        if (page._editing >= 0 || lines.currentIndex < 0) return
                        switch (event.key) {
                        case Qt.Key_Return: case Qt.Key_Enter:
                            if (event.modifiers !== Qt.NoModifier || !projectController.editable) return
                            lines._current().editRequested()
                            break
                        case Qt.Key_Space: lines._current().playRequested(); break
                        case Qt.Key_R:
                            if (event.modifiers !== Qt.NoModifier || !page.info.speaks) return
                            lines._current().sayAgainRequested()
                            break
                        default: return
                        }
                        event.accepted = true
                    }

                    delegate: LineItem {
                        id: lineItem
                        required property int index
                        required property var model
                        width: lines.width - Theme.scrollLane
                        row: index
                        start: model.start * 1000
                        original: model.original
                        result: model.result
                        edited: model.edited
                        hasResult: !!page.info.hasResult
                        speaks: !!page.info.speaks
                        speakerName: page.multiSpeaker ? page.speakerName(model.speaker) : ""
                        editable: projectController.editable
                        editing: page._editing === index
                        draftOriginal: page._draft.original
                        draftResult: page._draft.result
                        draftSpeaker: page._draft.speaker
                        speakers: page._speakerChoices
                        current: lines.playingRow === index
                        focused: lines.activeFocus && lines.currentIndex === index
                        onPlayRequested: { lines.currentIndex = index; player.playFrom(lineItem.start) }
                        onEditRequested: page._edit(index, { original: model.original, result: model.result, speaker: model.speaker })
                        onDrafted: (original, result, speaker) => page._draft = { original: original, result: result, speaker: speaker }
                        onEditSaved: { page.commit(); lines.forceActiveFocus() }
                        onEditDropped: { page._editing = -1; lines.forceActiveFocus() }
                        onSayAgainRequested: { page.commit(); projectController.sayAgain(index) }
                    }
                }
                EmptyState {
                    anchors.centerIn: parent
                    width: parent.width - 2 * Theme.spaceXl
                    visible: lines.count === 0
                    iconName: "captions"
                    title: page.active ? "Lines appear here as they are made" : "No lines yet"
                }
            }
        }

        // ── Foot ───────────────────────────────────────────────────────────
        Rectangle {
            id: foot
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(64, footRow.implicitHeight + 2 * Theme.spaceMd)
            color: Theme.surface
            Rectangle { width: parent.width; height: 1; color: Theme.border }

            RowLayout {
                id: footRow
                anchors.fill: parent
                anchors.leftMargin: Theme.spaceXl
                anchors.rightMargin: Theme.spaceXl
                spacing: Theme.spaceLg

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Theme.spaceXs
                    Text {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        text: page._next.text
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontBody
                        color: page.info.status === "failed" && !page.active ? Theme.danger : Theme.text
                        Accessible.role: Accessible.StaticText
                        Accessible.name: text
                    }
                    ProgressBar {
                        Layout.fillWidth: true
                        visible: page.running
                        from: 0
                        to: 1
                        value: studioController.progress
                        Accessible.name: "Progress"
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: page.running && text.length > 0
                        textFormat: Text.PlainText
                        text: Math.round(studioController.progress * 100) + "%" + Theme.dot + studioController.timeText
                        font.family: Theme.fontFamilySmall
                        font.pixelSize: Theme.fontCaption
                        color: Theme.textMuted
                        elide: Text.ElideRight
                    }
                }
                AppButton {
                    visible: page.active
                    iconName: "stop"
                    text: page.running ? "Stop" : "Cancel"
                    onClicked: studioController.stop(projectController.projectId)
                }
                AppButton {
                    visible: page.info.status === "failed" && !!page.info.settingsDiffer && !page.active
                    text: "Use current settings"
                    toolTipText: "Models, quality, and speed as Settings has them now"
                    onClicked: projectController.useSettings()
                }
                AppButton {
                    visible: page._next.action.length > 0
                    kind: "primary"
                    iconName: "play"
                    text: page._next.action
                    onClicked: page.update()
                }
            }
        }
    }
}
