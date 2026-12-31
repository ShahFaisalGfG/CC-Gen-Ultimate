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
    title: appController.appName

    property var _prefsWindow: null
    property var _modelsWindow: null
    // The page shown, by its place in `pages`: Home with its open project, Voices, and Workflow, which
    // joins the navigation pane once it is opened from Settings.
    readonly property int homePage: 0
    readonly property int voicesPage: 1
    readonly property int workflowPage: 2
    property int page: 0
    property bool workflowOpened: false
    readonly property bool projectShown: mainWin.page === mainWin.homePage && projectController.projectId.length > 0
    readonly property bool runBusy: studioController.busy || workflowController.busy
    readonly property real taskbarProgress: studioController.busy ? studioController.overallProgress
        : workflowController.busy ? workflowController.overallProgress : -1
    property bool _closeConfirmed: false

    // quitOnLastWindowClosed is disabled app-wide (see app.py) since it can misfire while a
    // QML window is still open, so closing the main window quits explicitly. While files are
    // processing it asks first, since closing stops them.
    onClosing: function(close) {
        mainWin._commit()
        if (mainWin.runBusy && !mainWin._closeConfirmed) {
            close.accepted = false
            stopDialog.closing = true
            stopDialog.open()
            return
        }
        Qt.quit()
    }

    // The PC stays awake while files are processed or a model downloads.
    readonly property bool working: mainWin.runBusy || voicesController.busy || readingController.busy
        || speakController.busy
        || modelsController.busy
    onWorkingChanged: appController.setKeepAwake(mainWin.working)
    // The command line may have worked on the projects while another window was in front.
    onActiveChanged: if (mainWin.active) studioController.refresh()

    onTaskbarProgressChanged: {
        if (mainWin.taskbarProgress < 0) appController.setTaskbarProgress(0, "none")
        else appController.setTaskbarProgress(mainWin.taskbarProgress, "normal")
    }

    function _reloadDefaults() {
        studioController.reloadDefaults()
        workflowController.reloadDefaults()
    }
    // An edit that is still being typed in the open project is kept.
    function _commit() {
        if (projectTab.item) (projectTab.item as ProjectPage).commit()
    }
    function showHome() {
        mainWin._commit()
        projectController.close()
        mainWin.page = mainWin.homePage
    }
    function openProject(id) {
        mainWin._commit()
        if (projectController.open(id)) mainWin.page = mainWin.homePage
    }
    function openWorkflow() {
        mainWin.workflowOpened = true
        mainWin.page = mainWin.workflowPage
    }
    // Esc and closing: the page's own run, or every run.
    function _stopRuns(all) {
        if (all || mainWin.page !== mainWin.workflowPage) studioController.stopAll()
        if (all || mainWin.page === mainWin.workflowPage) workflowController.cancelQueue()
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
            mainWin._prefsWindow.workflowRequested.connect(mainWin.openWorkflow)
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

    // ── Keyboard shortcuts ─────────────────────────────────────────────────

    Shortcut {
        sequences: [StandardKey.Open]
        onActivated: {
            if (mainWin.page === mainWin.workflowPage) workflowTab.openFiles()
            else { mainWin.showHome(); homeTab.openFiles() }
        }
    }
    Shortcut {
        sequence: "Ctrl+Shift+O"
        onActivated: {
            if (mainWin.page === mainWin.workflowPage) workflowTab.openFolder()
            else { mainWin.showHome(); homeTab.openFolder() }
        }
    }
    Shortcut {
        sequences: ["Ctrl+Return", "Ctrl+Enter", "F5"]
        onActivated: {
            if (mainWin.page === mainWin.workflowPage) workflowController.startQueue()
            else if (mainWin.projectShown) (projectTab.item as ProjectPage).update()
            else if (mainWin.page === mainWin.homePage) homeTab.start()
            else voicesTab.start()
        }
    }
    Shortcut {
        sequence: "Escape"
        enabled: mainWin.page === mainWin.workflowPage ? workflowController.busy : studioController.busy
        onActivated: { stopDialog.closing = false; stopDialog.open() }
    }
    Shortcut { sequence: "Alt+Left"; enabled: mainWin.projectShown; onActivated: mainWin.showHome() }
    Shortcut { sequence: "Ctrl+1"; onActivated: mainWin.showHome() }
    Shortcut { sequence: "Ctrl+2"; onActivated: mainWin.page = mainWin.voicesPage }
    Shortcut { sequence: "Ctrl+,"; onActivated: mainWin.openPreferences() }
    Shortcut { sequence: "Ctrl+M"; onActivated: mainWin.openModels() }
    Shortcut { sequence: "F1"; onActivated: aboutDialog.open() }
    // Notices from the shell actions (a file that moved), and the tab Explorer's menu opened files in.
    Connections {
        target: appController
        function onNotice(message) { toast.show(message) }
        function onOpenTab(key) {
            if (key === "workflow") mainWin.openWorkflow()
            else mainWin.showHome()
        }
    }
    Connections {
        target: studioController
        function onNotice(message) { toast.show(message) }
        function onOpenRequested(id) { mainWin.openProject(id) }
        function onLicenceNeeded(model, project) {
            licenceDialog.model = model
            licenceDialog.project = project
            licenceDialog.open()
        }
    }
    Connections {
        target: projectController
        function onNotice(message) { toast.show(message) }
    }
    Connections {
        target: voicesController
        function onNotice(message) { toast.show(message) }
        function onSaved(key) { toast.show(voicesController.nameOf(key) + " is saved in Voices.") }
    }
    Connections {
        target: readingController
        function onNotice(message) { toast.show(message) }
    }
    Connections {
        target: speakController
        function onNotice(message) { toast.show(message) }
        function onExported(path) { toast.show("Saved as " + path.split(/[\\/]/).pop() + ".") }
    }

    // A long run that ends while the window is in the background says so in a notification.
    Instantiator {
        model: [
            { label: "CC-Gen-Ultimate", controller: studioController },
            { label: "Workflow", controller: workflowController }
        ]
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
            if (success) {
                mainWin._reloadDefaults()
                return
            }
            licenceDialog._retry = false
            if (!mainWin._prefsWindow) toast.show("That couldn't be saved. " + error)
        }
    }

    // The detected hardware chose or changed the performance profile.
    Connections {
        target: performanceController
        function onNotice(message) { toast.show(message) }
        function onSettingsSaved() {
            prefsController.loadSettings()
            mainWin._reloadDefaults()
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

        // The pages down the left, as Windows 11's navigation pane: a page whose work runs turns a sync
        // arrow in place of its icon, and Settings at its foot opens Preferences.
        NavPane {
            id: navPane
            Layout.fillHeight: true
            Layout.preferredWidth: implicitWidth
            current: mainWin.page
            items: [{ text: "Home", icon: "home" }, { text: "Voices", icon: "mic" }]
                .concat(mainWin.workflowOpened ? [{ text: "Workflow", icon: "workflow" }] : [])
            busyItems: [studioController.busy, voicesController.busy || readingController.busy || speakController.busy, workflowController.busy]
            onSelected: index => {
                if (index === mainWin.homePage) mainWin.showHome()
                else mainWin.page = index
            }

            NavPaneItem {
                Layout.fillWidth: true
                compact: navPane.compact
                text: "Settings"
                iconName: "settings"
                toolTipText: "Ctrl+,"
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

                    Item {
                        HomePage {
                            id: homeTab
                            anchors.fill: parent
                            visible: !mainWin.projectShown
                            onProjectOpened: id => mainWin.openProject(id)
                        }
                        // Made when a project opens, so its player holds no file otherwise.
                        Loader {
                            id: projectTab
                            anchors.fill: parent
                            active: projectController.projectId.length > 0
                            sourceComponent: ProjectPage {
                                onBackRequested: mainWin.showHome()
                                onVoiceSaveRequested: (speaker, name) => {
                                    var info = projectController.info
                                    voicesTab.saveSpeaker(info.id, info.source, speaker, name)
                                }
                            }
                        }
                    }

                    VoicesPage { id: voicesTab }

                    TaskPage {
                        id: workflowTab
                        controller: workflowController
                        emptyResultsText: "Lines from every step appear here as they are made."
                        onNotice: message => toast.show(message)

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

                UpdateNotice {
                    id: updateNotice
                    Layout.fillWidth: true
                    Layout.margins: Theme.spaceMd
                    controller: updateController
                    visible: updateController.bannerVisible && !mainWin.runBusy
                }
            }
        }
    }

    // Files can be dropped anywhere; the Workflow page has its own queue to drop on.
    DropArea {
        id: dropArea
        anchors.fill: parent
        z: 40
        enabled: mainWin.page !== mainWin.workflowPage
        onEntered: drag => drag.accepted = drag.hasUrls
        onDropped: drop => {
            if (!drop.hasUrls) return
            mainWin.showHome()
            studioController.addFiles(drop.urls)
            drop.accept(Qt.CopyAction)
        }
        Rectangle {
            anchors.fill: parent
            visible: dropArea.containsDrag
            color: Theme.dropFill
            border.width: 2
            border.color: Theme.accentFill
        }
    }

    // Stopping a run (Esc or closing the window) is asked first, saying what stops.
    AppDialog {
        id: stopDialog
        property bool closing: false
        title: stopDialog.closing ? "Stop processing and close?" : "Stop processing?"
        width: Math.min(460, mainWin.width - 48)
        standardButtons: Dialog.Cancel
        actionText: stopDialog.closing ? "Stop and close" : "Stop"
        actionKind: "danger"
        onActionTriggered: {
            if (stopDialog.closing) {
                mainWin._closeConfirmed = true
                mainWin.close()
            } else mainWin._stopRuns(false)
        }
        DialogText {
            text: workflowController.busy && (stopDialog.closing || mainWin.page === mainWin.workflowPage)
                ? "A workflow is still running. Its unfinished files start over next time."
                : "What is finished so far is kept, and you can continue later."
        }
    }

    Toast {
        id: toast
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        // Just above the page's run bar, which grows when its message wraps.
        anchors.bottomMargin: (mainWin.page === mainWin.workflowPage ? workflowTab.runBarHeight
            : mainWin.projectShown && projectTab.item ? (projectTab.item as ProjectPage).footHeight
            : mainWin.page === mainWin.homePage ? homeTab.footHeight : 0)
            + (updateNotice.visible ? updateNotice.height + 2 * Theme.spaceMd : 0) + Theme.spaceLg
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

    // A project that was opened again needs a licence its options didn't need before.
    ModelTermsDialog {
        id: licenceDialog
        property string project: ""
        parent: Overlay.overlay
        onAccepted: licenceDialog._retry = true
        property bool _retry: false
    }
    Connections {
        target: studioController
        enabled: licenceDialog._retry
        function onSettingsChanged() {
            licenceDialog._retry = false
            studioController.run(licenceDialog.project)
        }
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
                            ["Ctrl+1, Ctrl+2", "key"], ["Home, Voices", "action"],
                            ["Alt+Left", "key"], ["Back to Home", "action"],
                            ["Ctrl+M", "key"], ["Models", "action"],
                            ["Ctrl+,", "key"], ["Settings", "action"],
                            ["F1", "key"], ["About", "action"],
                            ["In a project's lines", "heading"],
                            ["Space", "key"], ["Play from this line", "action"],
                            ["Enter", "key"], ["Edit", "action"],
                            ["Ctrl+Enter", "key"], ["Save the edit", "action"],
                            ["R", "key"], ["Say the line again", "action"]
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
