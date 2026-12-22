// qmllint disable unqualified
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "pages"

AppWindow {
    id: mainWin

    // Wide enough for the navigation pane, the queue, and the settings' labels beside their controls.
    width: 1280
    height: 760
    minimumWidth: 820
    minimumHeight: 560
    visible: true
    title: appController.appName + " " + appController.appVersion

    property var _prefsWindow: null
    property var _modelsWindow: null
    // The tab shown: its index in `tasks`, and so in the navigation pane.
    property int page: 0

    // Every tab, in the navigation pane's order. Shortcuts (Ctrl+1...), "Send to" menus, and the
    // About text all derive from this list, so adding a tab never means updating hard-coded indexes.
    readonly property var tasks: [
        { key: "generate", label: "Generate", icon: "mic", controller: generateController },
        { key: "translate", label: "Translate", icon: "globe", controller: translateController },
        { key: "transliterate", label: "Transliterate", icon: "characters", controller: transliterateController },
        { key: "dub", label: "Dub", icon: "speaker", controller: dubController },
        { key: "workflow", label: "Workflow", icon: "workflow", controller: workflowController }
    ]
    readonly property var currentPage: pages.children[mainWin.page]
    readonly property var currentController: mainWin.tasks[mainWin.page].controller
    // The tabs running a queue now, and the first of them (its progress goes on the taskbar).
    readonly property var busyTasks: mainWin.tasks.filter(t => t.controller.busy)
    readonly property var busyController: mainWin.busyTasks.length > 0 ? mainWin.busyTasks[0].controller : null
    readonly property real taskbarProgress: mainWin.busyController ? mainWin.busyController.overallProgress : -1
    property bool _closeConfirmed: false

    // quitOnLastWindowClosed is disabled app-wide (see app.py) since it can misfire while a
    // QML window is still open, so closing the main window quits explicitly. While files are
    // processing it asks first, since closing stops them.
    onClosing: function(close) {
        if (mainWin.busyTasks.length > 0 && !mainWin._closeConfirmed) {
            close.accepted = false
            stopDialog.closing = true
            stopDialog.open()
            return
        }
        Qt.quit()
    }

    // The PC stays awake while files are processed or a model downloads.
    readonly property bool working: mainWin.busyTasks.length > 0 || modelsController.busy
    onWorkingChanged: appController.setKeepAwake(mainWin.working)

    onTaskbarProgressChanged: {
        if (mainWin.taskbarProgress < 0) appController.setTaskbarProgress(0, "none")
        else appController.setTaskbarProgress(mainWin.taskbarProgress, "normal")
    }

    // What stops: every running tab when closing, else the current one.
    function _stopSummary(all) {
        var running = all ? mainWin.busyTasks : mainWin.tasks.filter(t => t.controller === mainWin.currentController)
        return running.map(t => t.label + " (file " + t.controller.runPosition + " of " + t.controller.runTotal + ")")
            .join(", ")
    }

    titleActions: [
        AppButton {
            kind: "ghost"
            compact: true
            text: "Models"
            iconName: "library"
            focusPolicy: Qt.TabFocus
            onClicked: mainWin.openModels()
        },
        AppButton {
            kind: "ghost"
            compact: true
            iconName: "info"
            toolTipText: "About " + appController.appName + " (F1)"
            focusPolicy: Qt.TabFocus
            onClicked: aboutDialog.open()
        }
    ]

    // ── Windows ────────────────────────────────────────────────────────────

    function openPreferences() {
        if (!mainWin._prefsWindow) {
            var comp = Qt.createComponent("PreferencesWindow.qml")
            if (comp.status !== Component.Ready) { console.error(comp.errorString()); return }
            mainWin._prefsWindow = comp.createObject(mainWin)
            // Dropped once hidden: Preferences can cancel its close to ask about unsaved edits.
            mainWin._prefsWindow.visibleChanged.connect(function() {
                if (mainWin._prefsWindow && !mainWin._prefsWindow.visible) mainWin._prefsWindow = null
            })
        }
        mainWin._prefsWindow.show()
        mainWin._prefsWindow.raise()
        mainWin._prefsWindow.requestActivate()
    }

    function openModels() {
        if (!mainWin._modelsWindow) {
            var comp = Qt.createComponent("ManageModelsWindow.qml")
            if (comp.status !== Component.Ready) { console.error(comp.errorString()); return }
            mainWin._modelsWindow = comp.createObject(mainWin)
            mainWin._modelsWindow.visibleChanged.connect(function() {
                if (mainWin._modelsWindow && !mainWin._modelsWindow.visible) mainWin._modelsWindow = null
            })
        }
        mainWin._modelsWindow.show()
        mainWin._modelsWindow.raise()
        mainWin._modelsWindow.requestActivate()
    }

    // Hand a finished file's results to another tab, each with the language it is in.
    function sendFiles(fromKey, toKey, sourcePath, outputs) {
        var from = mainWin.tasks.findIndex(t => t.key === fromKey)
        var to = mainWin.tasks.findIndex(t => t.key === toKey)
        if (from < 0 || to < 0 || outputs.length === 0) return
        var languages = outputs.map(path => mainWin.tasks[from].controller.outputLanguage(path))
        mainWin.tasks[to].controller.receiveFiles(outputs, sourcePath, languages)
        mainWin.page = to
    }

    function sendTargetsFor(keys) {
        return mainWin.tasks.filter(t => keys.indexOf(t.key) >= 0).map(t => ({ key: t.key, label: t.label + " tab" }))
    }

    // ── Keyboard shortcuts ─────────────────────────────────────────────────

    Shortcut { sequences: [StandardKey.Open]; onActivated: mainWin.currentPage.openFiles() }
    Shortcut { sequence: "Ctrl+Shift+O"; onActivated: mainWin.currentPage.openFolder() }
    Shortcut { sequences: ["Ctrl+Return", "Ctrl+Enter", "F5"]; onActivated: mainWin.currentController.startQueue() }
    Shortcut {
        sequence: "Escape"
        enabled: mainWin.currentController.busy
        onActivated: { stopDialog.closing = false; stopDialog.open() }
    }
    Shortcut { sequence: "Ctrl+,"; onActivated: mainWin.openPreferences() }
    Shortcut { sequence: "Ctrl+M"; onActivated: mainWin.openModels() }
    Shortcut { sequence: "F1"; onActivated: aboutDialog.open() }
    Instantiator {
        model: mainWin.tasks.length
        delegate: Shortcut {
            required property int index
            sequence: "Ctrl+" + (index + 1)
            onActivated: mainWin.page = index
        }
    }

    // Notices from the shell actions (a file that moved), and the tab Explorer's menu opened files in.
    Connections {
        target: appController
        function onNotice(message) { toast.show(message) }
        function onOpenTab(key) {
            var index = mainWin.tasks.findIndex(t => t.key === key)
            if (index >= 0) mainWin.page = index
        }
    }

    // A long run that ends while the window is in the background says so in a notification.
    Instantiator {
        model: mainWin.tasks
        delegate: Connections {
            required property var modelData
            target: modelData.controller
            function onRunFinished(summary, done, failed, seconds, cancelled) {
                if (!cancelled && seconds >= 60)
                    appController.notify(modelData.label + (failed > 0 ? " finished with failures" : " finished"), summary)
                if (failed > 0) appController.setTaskbarProgress(1, "error")
            }
        }
    }

    Connections {
        target: prefsController
        function onSaveFinished(success, error) {
            if (!success) return
            for (var i = 0; i < mainWin.tasks.length; i++) mainWin.tasks[i].controller.reloadDefaults()
        }
    }

    // The detected hardware chose or changed the performance profile.
    Connections {
        target: performanceController
        function onNotice(message) { toast.show(message) }
        function onSettingsSaved() {
            prefsController.loadSettings()
            for (var i = 0; i < mainWin.tasks.length; i++) mainWin.tasks[i].controller.reloadDefaults()
        }
    }

    // The result of Check now; Preferences and the About dialog show it in place while open.
    Connections {
        target: updateController
        function onNotice(message) {
            if (!mainWin._prefsWindow && !aboutDialog.visible) toast.show(message)
        }
    }

    // ── Layout ─────────────────────────────────────────────────────────────

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // The tabs down the left, as Windows 11's navigation pane: a running tab turns a sync arrow in
        // place of its icon, and Settings at its foot opens Preferences.
        NavPane {
            id: navPane
            Layout.fillHeight: true
            Layout.preferredWidth: implicitWidth
            current: mainWin.page
            items: mainWin.tasks.map(t => ({ text: t.label, icon: t.icon }))
            busyItems: mainWin.tasks.map(t => t.controller.busy)
            onSelected: index => mainWin.page = index

            NavPaneItem {
                Layout.fillWidth: true
                compact: navPane.compact
                text: "Settings"
                iconName: "settings"
                toolTipText: "Preferences (Ctrl+,)"
                onClicked: mainWin.openPreferences()
            }
        }

        // The page area: a light layer with a rounded top-left corner over the window's Mica, as
        // Windows 11 sets a page apart from its navigation pane.
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            Rectangle {
                width: parent.width + radius
                height: parent.height + radius
                radius: Theme.radiusLarge
                color: Theme.layer
                border.width: 1
                border.color: Theme.border
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 1
                anchors.leftMargin: 1
                spacing: 0

                StackLayout {
                    id: pages
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: mainWin.page

                    TaskPage {
                        controller: generateController
                        sendTargets: mainWin.sendTargetsFor(["translate", "transliterate", "dub"])
                        emptyResultsText: "Subtitles appear here as each file is transcribed."
                        onSendRequested: (target, path, outputs) => mainWin.sendFiles("generate", target, path, outputs)
                        onNotice: message => toast.show(message)
                        onPreferencesRequested: mainWin.openPreferences()

                        GenerateSettings {
                            Layout.fillWidth: true
                            options: generateController.options
                            onOptionChanged: (key, value) => generateController.setOption(key, value)
                        }
                        OutputSettings {
                            Layout.fillWidth: true
                            options: generateController.options
                            namingExample: "movie.srt"
                            onOptionChanged: (key, value) => generateController.setOption(key, value)
                            onFormatToggled: (code, enabled) => generateController.setFormat(code, enabled)
                        }
                    }

                    TaskPage {
                        controller: translateController
                        sendTargets: mainWin.sendTargetsFor(["transliterate", "dub"])
                        emptyResultsText: "Each line and its translation appear here."
                        onSendRequested: (target, path, outputs) => mainWin.sendFiles("translate", target, path, outputs)
                        onNotice: message => toast.show(message)
                        onPreferencesRequested: mainWin.openPreferences()

                        TranslateSettings {
                            Layout.fillWidth: true
                            forTab: true
                            options: translateController.options
                            onOptionChanged: (key, value) => translateController.setOption(key, value)
                        }
                        OutputSettings {
                            Layout.fillWidth: true
                            options: translateController.options
                            namingExample: "movie_ur.srt"
                            onOptionChanged: (key, value) => translateController.setOption(key, value)
                            onFormatToggled: (code, enabled) => translateController.setFormat(code, enabled)
                        }
                    }

                    TaskPage {
                        controller: transliterateController
                        sendTargets: mainWin.sendTargetsFor(["translate", "dub"])
                        emptyResultsText: "Each line and its new script appear here."
                        onSendRequested: (target, path, outputs) => mainWin.sendFiles("transliterate", target, path, outputs)
                        onNotice: message => toast.show(message)
                        onPreferencesRequested: mainWin.openPreferences()

                        TransliterateSettings {
                            Layout.fillWidth: true
                            forTab: true
                            options: transliterateController.options
                            onOptionChanged: (key, value) => transliterateController.setOption(key, value)
                        }
                        OutputSettings {
                            Layout.fillWidth: true
                            options: transliterateController.options
                            namingExample: "movie_tr_ur_roman.srt"
                            onOptionChanged: (key, value) => transliterateController.setOption(key, value)
                            onFormatToggled: (code, enabled) => transliterateController.setFormat(code, enabled)
                        }
                    }

                    TaskPage {
                        controller: dubController
                        allowCompanion: true
                        emptyResultsText: "The lines being spoken appear here."
                        onNotice: message => toast.show(message)
                        onPreferencesRequested: mainWin.openPreferences()

                        DubSettings {
                            Layout.fillWidth: true
                            forTab: true
                            options: dubController.options
                            onOptionChanged: (key, value) => dubController.setOption(key, value)
                        }
                        OutputSettings {
                            Layout.fillWidth: true
                            options: dubController.options
                            showFormats: false
                            namingExample: "movie_dub_es.mkv"
                            onOptionChanged: (key, value) => dubController.setOption(key, value)
                        }
                    }

                    TaskPage {
                        controller: workflowController
                        sendTargets: mainWin.sendTargetsFor(["translate", "transliterate", "dub"])
                        emptyResultsText: "Lines from every step appear here as they are made."
                        onSendRequested: (target, path, outputs) => mainWin.sendFiles("workflow", target, path, outputs)
                        onNotice: message => toast.show(message)
                        onPreferencesRequested: mainWin.openPreferences()

                        WorkflowEditor {
                            Layout.fillWidth: true
                        }
                        OutputSettings {
                            Layout.fillWidth: true
                            options: workflowController.options
                            namingExample: "movie.srt, movie_ur.srt, movie_dub_ur.mkv"
                            onOptionChanged: (key, value) => workflowController.setOption(key, value)
                            onFormatToggled: (code, enabled) => workflowController.setFormat(code, enabled)
                        }
                    }
                }
            }
        }
    }

    // Stopping a run (Esc or closing the window) is asked first, saying what stops.
    AppDialog {
        id: stopDialog
        property bool closing: false
        title: stopDialog.closing ? "Stop processing and close?" : "Stop processing?"
        width: Math.min(460, mainWin.width - 48)
        standardButtons: Dialog.Cancel

        ColumnLayout {
            anchors.fill: parent
            spacing: Theme.spaceMd
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: "Still processing: " + mainWin._stopSummary(stopDialog.closing) + ". "
                    + (stopDialog.closing ? "The queue isn't kept." : "Unfinished files stay in the queue.")
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontBody
                color: Theme.text
                wrapMode: Text.WordWrap
            }
            RowLayout {
                spacing: Theme.spaceSm
                AppButton {
                    kind: "danger"
                    text: stopDialog.closing ? "Stop and close" : "Stop"
                    onClicked: {
                        stopDialog.close()
                        if (stopDialog.closing) {
                            mainWin._closeConfirmed = true
                            mainWin.close()
                        } else {
                            mainWin.currentController.cancelQueue()
                        }
                    }
                }
                AppButton {
                    kind: "primary"
                    text: "Keep going"
                    onClicked: stopDialog.close()
                }
            }
        }
    }

    Toast {
        id: toast
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        // Just above the current tab's run bar, which grows when its message wraps.
        anchors.bottomMargin: (mainWin.currentPage ? mainWin.currentPage.runBarHeight : 0) + Theme.spaceLg
        z: 50
    }

    // A long run ended while the app was in the background: a card at the bottom-right of the
    // screen the window is on. A click brings the window forward.
    NotificationCard {
        id: desktopNotice
        anchorWindow: mainWin
        timeoutMs: 20000
        clickable: true
        hideWhenAppActive: true
        onClicked: {
            if (mainWin.visibility === Window.Minimized) mainWin.showNormal()
            else mainWin.show()
            mainWin.raise()
            mainWin.requestActivate()
        }
    }
    Connections {
        target: appController
        function onNotification(heading, message) { desktopNotice.show(heading, message, "", "") }
    }

    // ── About ──────────────────────────────────────────────────────────────

    AppDialog {
        id: aboutDialog
        title: "About " + appController.appName
        width: Math.min(480, mainWin.width - 48)
        // A short window scrolls the dialog's text instead of cutting it off; the scroll bar sits in
        // the dialog's right margin.
        height: Math.min(implicitHeight, (parent ? parent.height : mainWin.height) - 2 * Theme.spaceSm)
        standardButtons: Dialog.Close
        defaultButton: Dialog.Close

        Flickable {
            id: aboutScroll
            anchors.fill: parent
            anchors.rightMargin: -Theme.scrollLane
            implicitHeight: aboutColumn.implicitHeight
            contentHeight: aboutColumn.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: AppScrollBar {}

            FocusScroll { flickable: aboutScroll }

            ColumnLayout {
                id: aboutColumn
                width: aboutScroll.width - Theme.scrollLane
                spacing: Theme.spaceMd

                RowLayout {
                    spacing: Theme.spaceLg
                    Image {
                        source: "../assets/icons/Square44x44Logo.targetsize-48.png"
                        Layout.preferredWidth: 48
                        Layout.preferredHeight: 48
                        fillMode: Image.PreserveAspectFit
                        Accessible.ignored: true
                    }
                    ColumnLayout {
                        spacing: 2
                        Text {
                            textFormat: Text.PlainText
                            text: appController.appName + " " + appController.appVersion
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSubtitle
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            text: "By " + appController.appAuthor
                            font.family: Theme.fontFamilySmall
                            font.pixelSize: Theme.fontCaption
                            color: Theme.textMuted
                        }
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: appController.appDescription + ". Your files never leave this PC."
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontBody
                    color: Theme.text
                    wrapMode: Text.WordWrap
                }
                // Every shortcut, in a two-column table: keys, then what they do.
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: Theme.spaceLg
                    rowSpacing: 2
                    Accessible.role: Accessible.Table
                    Accessible.name: "Keyboard shortcuts"

                    Repeater {
                        // [text, kind]: a key, what it does, or a heading across both columns.
                        model: [
                            ["Ctrl+O", "key"], ["Add files", "action"],
                            ["Ctrl+Shift+O", "key"], ["Add a folder", "action"],
                            ["Ctrl+Enter or F5", "key"], ["Start", "action"],
                            ["Esc", "key"], ["Stop", "action"],
                            ["Ctrl+1 to Ctrl+5", "key"], ["Tabs", "action"],
                            ["Ctrl+M", "key"], ["Models", "action"],
                            ["Ctrl+,", "key"], ["Preferences", "action"],
                            ["F1", "key"], ["About", "action"],
                            ["In the queue", "heading"],
                            ["Space", "key"], ["Select or clear a file", "action"],
                            ["Ctrl+A", "key"], ["Select all", "action"],
                            ["Delete", "key"], ["Remove from the queue", "action"],
                            ["Shift+F10 or Menu", "key"], ["More actions", "action"]
                        ]
                        delegate: Text {
                            required property var modelData
                            textFormat: Text.PlainText
                            Layout.columnSpan: modelData[1] === "heading" ? 2 : 1
                            Layout.topMargin: modelData[1] === "heading" ? Theme.spaceXs : 0
                            Layout.fillWidth: modelData[1] === "action"
                            text: modelData[0]
                            font.family: Theme.fontFamilySmall
                            font.pixelSize: Theme.fontCaption
                            font.weight: modelData[1] === "action" ? Font.Normal : Font.DemiBold
                            color: modelData[1] === "action" ? Theme.textMuted : Theme.text
                            wrapMode: Text.WordWrap
                        }
                    }
                }
                RowLayout {
                    spacing: Theme.spaceSm
                    AppButton {
                        text: "Check for updates"
                        iconName: "sync"
                        enabled: updateController.status !== "checking" && updateController.status !== "downloading"
                        onClicked: updateController.checkNow()
                    }
                    AppButton {
                        kind: "ghost"
                        text: "Download page"
                        iconName: "openExternal"
                        onClicked: updateController.openDownloadPage()
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Theme.spaceXs
                    AppButton {
                        kind: "ghost"
                        compact: true
                        text: "Privacy policy"
                        iconName: "openExternal"
                        onClicked: Qt.openUrlExternally(appController.privacyUrl)
                    }
                    AppButton {
                        kind: "ghost"
                        compact: true
                        text: "Licences"
                        iconName: "openExternal"
                        onClicked: Qt.openUrlExternally(appController.licensesUrl)
                    }
                    AppButton {
                        kind: "ghost"
                        compact: true
                        text: "Report a problem"
                        iconName: "openExternal"
                        onClicked: Qt.openUrlExternally(appController.issuesUrl)
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: updateController.message
                    font.family: Theme.fontFamilySmall
                    font.pixelSize: Theme.fontCaption
                    color: updateController.status === "error" ? Theme.danger : Theme.textMuted
                    wrapMode: Text.WordWrap
                    Accessible.role: Accessible.StaticText
                    Accessible.name: text
                }
            }
        }
    }
}
