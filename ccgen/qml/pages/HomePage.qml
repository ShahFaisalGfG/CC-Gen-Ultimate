// qmllint disable unqualified
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

// Where work starts: drop files, pick a goal, press Start. Below it, the projects made so far.
Item {
    id: page

    readonly property bool hasFiles: studioController.files.length > 0
    readonly property real footHeight: foot.height
    // Projects shown before "Show all".
    readonly property int _recent: 6
    property bool _showAll: false

    signal projectOpened(string id)

    function openFiles() { filePicker.open() }
    function openFolder() { folderPicker.open() }
    function start() {
        if (!page.hasFiles) page.openFiles()
        else if (startButton.enabled) studioController.start()
    }

    function _goalStep(step) {
        var goals = studioController.goals.filter(g => g.enabled)
        var index = goals.findIndex(g => g.code === studioController.goal)
        var next = goals[(index + step + goals.length) % goals.length]
        studioController.setGoal(next.code)
        for (var i = 0; i < tiles.count; i++) {
            var tile = tiles.itemAt(i) as GoalTile
            if (tile && tile.chosen) tile.forceActiveFocus(Qt.TabFocusReason)
        }
    }

    FileDialog {
        id: filePicker
        title: "Choose files"
        fileMode: FileDialog.OpenFiles
        nameFilters: [
            "Usable files (" + studioController.acceptedExtensions.map(ext => "*." + ext).join(" ") + ")",
            "All files (*)"
        ]
        onAccepted: studioController.addFiles(selectedFiles)
    }
    FolderDialog {
        id: folderPicker
        title: "Add every usable file in a folder"
        onAccepted: studioController.addFolder(selectedFolder.toString())
    }

    AppDialog {
        id: removeDialog
        property var project: ({})
        parent: Overlay.overlay
        title: "Remove this project?"
        width: Math.min(440, page.width - 48)
        standardButtons: Dialog.Cancel
        actionText: "Remove"
        actionKind: "danger"
        onActionTriggered: studioController.removeProject(removeDialog.project.id)
        DialogText {
            text: "Your edits to " + (removeDialog.project.name || "") + " are deleted. The original and the finished files stay."
        }
    }

    Flickable {
        id: scroll
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: foot.top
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
            spacing: Theme.spaceLg

            // Projects the last session didn't finish.
            WarningNotice {
                Layout.fillWidth: true
                visible: studioController.unfinishedCount > 0
                iconName: "info"
                text: studioController.unfinishedCount === 1 ? "One project was interrupted."
                    : studioController.unfinishedCount + " projects were interrupted."
                AppButton { compact: true; text: "Continue"; onClicked: studioController.continueUnfinished() }
                AppButton {
                    kind: "ghost"; compact: true; iconName: "close"; toolTipText: "Not now"
                    onClicked: studioController.dismissUnfinished()
                }
            }

            // ── Files ──────────────────────────────────────────────────────
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: dropContent.implicitHeight + 2 * (page.hasFiles ? Theme.spaceLg : Theme.spaceXl)
                radius: Theme.radiusLarge
                color: Theme.surface
                border.width: 1
                border.color: Theme.borderStrong

                ColumnLayout {
                    id: dropContent
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Theme.spaceLg
                    spacing: Theme.spaceMd

                    EmptyState {
                        Layout.alignment: Qt.AlignHCenter
                        Layout.maximumWidth: 460
                        visible: !page.hasFiles
                        iconName: "video"
                        title: "Drop a video, audio, or subtitle file"
                    }
                    // A long list scrolls in place, so the goals below it stay near.
                    ListView {
                        id: fileList
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(contentHeight, 4.5 * Theme.controlHeight)
                        visible: page.hasFiles
                        clip: true
                        interactive: contentHeight > height
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: AppScrollBar {}
                        FocusScroll { flickable: fileList }
                        Accessible.role: Accessible.List
                        Accessible.name: "Files to work on"

                        // The list stays where it is when a file leaves it.
                        function takeOut(path) {
                            var at = fileList.contentY
                            studioController.removeFile(path)
                            fileList.forceLayout()
                            fileList.contentY = Math.max(0, Math.min(at, fileList.contentHeight - fileList.height))
                        }
                        model: studioController.files
                        delegate: RowLayout {
                            id: fileRow
                            required property var modelData
                            width: fileList.width - (fileList.interactive ? Theme.scrollLane : 0)
                            height: Theme.controlHeight
                            spacing: Theme.spaceSm
                            Icon { name: fileRow.modelData.subtitle ? "captions" : "video"; color: Theme.accent }
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: fileRow.modelData.name + (fileRow.modelData.textName && !fileRow.modelData.subtitle
                                    ? Theme.dot + "with " + fileRow.modelData.textName : "")
                                    + (fileRow.modelData.language ? Theme.dot + fileRow.modelData.language : "")
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontBody
                                color: Theme.text
                                elide: Text.ElideMiddle
                            }
                            AppButton {
                                kind: "ghost"; compact: true; iconName: "close"
                                toolTipText: "Take out " + fileRow.modelData.name
                                onClicked: fileList.takeOut(fileRow.modelData.path)
                            }
                        }
                    }
                    RowLayout {
                        Layout.alignment: page.hasFiles ? Qt.AlignLeft : Qt.AlignHCenter
                        spacing: Theme.spaceSm
                        AppButton {
                            kind: page.hasFiles ? "secondary" : "primary"
                            iconName: "add"
                            text: page.hasFiles ? "Add more" : "Choose files"
                            toolTipText: "Ctrl+O"
                            onClicked: page.openFiles()
                        }
                        AppButton {
                            kind: page.hasFiles ? "ghost" : "secondary"
                            iconName: "folder"
                            text: "Add a folder"
                            toolTipText: "Ctrl+Shift+O"
                            onClicked: page.openFolder()
                        }
                        AppButton {
                            visible: page.hasFiles
                            kind: "ghost"
                            text: "Clear"
                            onClicked: studioController.clearFiles()
                        }
                        Spinner { visible: studioController.scanning; running: studioController.scanning }
                    }
                }
            }

            // ── Goal ───────────────────────────────────────────────────────
            GridLayout {
                Layout.fillWidth: true
                columns: column.width >= 640 ? 5 : column.width >= 480 ? 3 : 2
                columnSpacing: Theme.spaceSm
                rowSpacing: Theme.spaceSm
                Accessible.role: Accessible.Grouping
                Accessible.name: "What to make"

                Repeater {
                    id: tiles
                    model: studioController.goals
                    delegate: GoalTile {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        text: modelData.label
                        iconName: modelData.icon
                        description: modelData.text
                        enabled: modelData.enabled
                        chosen: studioController.goal === modelData.code
                        activeFocusOnTab: chosen || activeFocus
                        onClicked: studioController.setGoal(modelData.code)
                        Keys.onLeftPressed: page._goalStep(-1)
                        Keys.onRightPressed: page._goalStep(1)
                    }
                }
            }

            Card {
                Layout.fillWidth: true
                title: (studioController.goals.find(g => g.code === studioController.goal) || ({ label: "" })).label
                visible: page.hasFiles

                GoalOptions {
                    Layout.fillWidth: true
                    goal: studioController.goal
                    options: studioController.options
                    needsTextLanguage: studioController.needsTextLanguage
                    licence: studioController.pendingLicence
                    onOptionChanged: (key, value) => studioController.setOption(key, value)
                }
            }

            // ── Projects ───────────────────────────────────────────────────
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.spaceSm
                visible: studioController.projects.length > 0
                Text {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: "Projects"
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSubtitle
                    font.weight: Font.DemiBold
                    color: Theme.text
                    Accessible.role: Accessible.Heading
                    Accessible.name: text
                }
                AppButton {
                    visible: studioController.busy
                    kind: "ghost"
                    compact: true
                    iconName: "stop"
                    text: "Stop all"
                    onClicked: studioController.stopAll()
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceSm
                Repeater {
                    model: page._showAll ? studioController.projects : studioController.projects.slice(0, page._recent)
                    delegate: ProjectItem {
                        required property var modelData
                        Layout.fillWidth: true
                        project: modelData
                        progress: studioController.currentId === modelData.id ? studioController.progress : -1
                        stage: studioController.currentId === modelData.id ? studioController.stage : ""
                        onClicked: page.projectOpened(modelData.id)
                        onContinueRequested: studioController.run(modelData.id)
                        onStopRequested: studioController.stop(modelData.id)
                        onRemoveRequested: { removeDialog.project = modelData; removeDialog.open() }
                    }
                }
            }
            AppButton {
                visible: studioController.projects.length > page._recent
                kind: "ghost"
                text: page._showAll ? "Show fewer" : "Show all " + studioController.projects.length
                onClicked: page._showAll = !page._showAll
            }
        }
    }

    // ── Foot: what Start waits for or downloads, always in view ────────────
    Rectangle {
        id: foot
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: page.hasFiles ? Math.max(64, footRow.implicitHeight + 2 * Theme.spaceMd) : 0
        visible: page.hasFiles
        color: Theme.surface
        Rectangle { width: parent.width; height: 1; color: Theme.border }

        RowLayout {
            id: footRow
            x: column.x
            width: column.width
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.spaceLg
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: studioController.blocker || studioController.downloadNote
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamilySmall
                font.pixelSize: Theme.fontCaption
                color: studioController.blocker ? Theme.warning : Theme.textMuted
                Accessible.role: Accessible.StaticText
                Accessible.name: text
            }
            AppButton {
                id: startButton
                kind: "primary"
                iconName: "play"
                text: studioController.files.length > 1 ? "Start " + studioController.files.length + " files" : "Start"
                toolTipText: "Ctrl+Enter"
                enabled: studioController.blocker.length === 0
                onClicked: studioController.start()
            }
        }
    }
}
