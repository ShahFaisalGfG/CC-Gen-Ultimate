import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

// The layout every task tab shares: its queue on the left, its settings and live results on
// the right, and its run bar along the bottom. The settings cards are the page's children.
Item {
    id: page

    required property var controller
    property var sendTargets: []
    property bool allowCompanion: false
    property string emptyResultsText: "Lines appear here as each file is processed."
    default property alias settingsContent: settingsColumn.data
    // The run bar's height, so the window's toasts sit just above it.
    readonly property real runBarHeight: runBar.height

    signal sendRequested(string target, string path, var outputs)
    signal notice(string message)
    // "Change" beside what the tab relies on: open the Preferences.
    signal preferencesRequested()

    function openFiles() { queuePanel.openFiles() }
    function openFolder() { queuePanel.openFolder() }
    function showSettings() { innerTabs.current = 0 }

    Connections {
        target: page.controller
        function onNotice(message) { page.notice(message) }
        function onExistingFound(count, example) {
            existingDialog.count = count
            existingDialog.example = example
            existingDialog.open()
        }
    }

    // Asked once per run when results are already there; nothing is replaced without an answer.
    AppDialog {
        id: existingDialog
        property int count: 0
        property string example: ""
        parent: Overlay.overlay
        title: existingDialog.count === 1 ? "Its results are already there" : "Some results are already there"
        width: Math.min(460, page.width - 48)
        standardButtons: Dialog.Cancel

        ColumnLayout {
            anchors.fill: parent
            spacing: Theme.spaceMd
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: existingDialog.count === 1 ? existingDialog.example + " already has results."
                    : existingDialog.count + " files, such as " + existingDialog.example + ", already have results."
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.text
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.spaceSm
                AppButton {
                    kind: "primary"
                    text: "Keep both"
                    toolTipText: "The new files get \" (2)\" in their names"
                    onClicked: { existingDialog.close(); page.controller.startWith("keep_both") }
                }
                AppButton {
                    text: "Skip them"
                    onClicked: { existingDialog.close(); page.controller.startWith("skip") }
                }
                AppButton {
                    kind: "danger"
                    text: "Replace"
                    onClicked: { existingDialog.close(); page.controller.startWith("replace") }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        SplitView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: Qt.Horizontal

            // On the main window's page layer, like the tab strip beside it.
            handle: Rectangle {
                implicitWidth: 5
                color: SplitHandle.pressed || SplitHandle.hovered ? Theme.accentSoft : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 1
                    height: parent.height
                    color: Theme.border
                }
            }

            QueuePanel {
                id: queuePanel
                SplitView.preferredWidth: 380
                SplitView.minimumWidth: 280
                SplitView.maximumWidth: 600
                controller: page.controller
                sendTargets: page.sendTargets
                allowCompanion: page.allowCompanion
                onSendRequested: (target, path, outputs) => page.sendRequested(target, path, outputs)
            }

            ColumnLayout {
                SplitView.fillWidth: true
                SplitView.minimumWidth: 320
                spacing: 0

                // The settings and the live results, on the main window's page layer.
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: innerTabs.implicitHeight + 2 * Theme.spaceSm + 1

                    NavTabs {
                        id: innerTabs
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.spaceXl
                        anchors.top: parent.top
                        anchors.topMargin: Theme.spaceSm
                        tabs: [
                            { text: "Settings", icon: "settings" },
                            { text: results.count > 0 ? "Results (" + results.count + ")" : "Results", icon: "captions" }
                        ]
                        onSelected: index => innerTabs.current = index
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                }

                StackLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: innerTabs.current

                    ScrollView {
                        id: settingsPage
                        contentWidth: availableWidth
                        clip: true
                        // The app's scroll bar, placed where the style puts its own.
                        ScrollBar.vertical: AppScrollBar {
                            parent: settingsPage
                            x: settingsPage.mirrored ? 0 : settingsPage.width - width
                            y: settingsPage.topPadding
                            height: settingsPage.availableHeight
                        }

                        FocusScroll { flickable: settingsPage.contentItem as Flickable }

                        ColumnLayout {
                            // Settings read best in a column; maximized, the rest stays empty.
                            width: Math.min(settingsPage.availableWidth, 760 + 2 * Theme.spaceXl)
                            spacing: Theme.spaceLg

                            Item { Layout.preferredHeight: Theme.spaceXs }

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.leftMargin: Theme.spaceXl
                                Layout.rightMargin: Theme.spaceXl
                                Layout.preferredHeight: lockedText.implicitHeight + 2 * Theme.spaceMd
                                radius: Theme.radius
                                color: Theme.accentSoft
                                visible: page.controller.busy

                                Text {
                                    id: lockedText
                                    anchors.fill: parent
                                    anchors.margins: Theme.spaceMd
                                    textFormat: Text.PlainText
                                    text: "Locked while files are processing."
                                    font.family: Theme.fontFamilySmall
                                    font.pixelSize: Theme.fontCaption
                                    color: Theme.text
                                    wrapMode: Text.WordWrap
                                }
                            }

                            // What the tab runs with besides its own options (the saved Generate model, and
                            // for dubbing the translation model), so nothing it relies on is hidden.
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.leftMargin: Theme.spaceXl
                                Layout.rightMargin: Theme.spaceXl
                                visible: page.controller.reliesOn.length > 0
                                spacing: Theme.spaceSm

                                Icon {
                                    name: "info"
                                    size: Theme.iconMd
                                    color: Theme.textMuted
                                }
                                Text {
                                    Layout.fillWidth: true
                                    textFormat: Text.PlainText
                                    text: page.controller.reliesOn
                                    font.family: Theme.fontFamilySmall
                                    font.pixelSize: Theme.fontCaption
                                    color: Theme.textMuted
                                    wrapMode: Text.WordWrap
                                }
                                AppButton {
                                    kind: "ghost"
                                    compact: true
                                    text: "Change"
                                    toolTipText: "In Preferences (Ctrl+,)"
                                    onClicked: page.preferencesRequested()
                                }
                            }

                            ColumnLayout {
                                id: settingsColumn
                                Layout.fillWidth: true
                                Layout.leftMargin: Theme.spaceXl
                                Layout.rightMargin: Theme.spaceXl
                                spacing: Theme.spaceLg
                                enabled: !page.controller.busy
                            }

                            Item { Layout.preferredHeight: Theme.spaceLg }
                        }
                    }

                    ResultsView {
                        id: results
                        controller: page.controller
                        emptyText: page.emptyResultsText
                        onFirstFileStarted: innerTabs.current = 1
                    }
                }
            }
        }

        RunBar {
            id: runBar
            Layout.fillWidth: true
            controller: page.controller
            updates: updateController  // qmllint disable unqualified
            models: modelsController  // qmllint disable unqualified
            onLanguageRequested: path => queuePanel.showRow(path)
        }
    }
}
