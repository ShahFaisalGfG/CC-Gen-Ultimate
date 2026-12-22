// qmllint disable unqualified
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

// Preferences, saved as each one changes (as in the sister apps): Close, Esc, and the title bar only
// close the window.
AppWindow {
    id: prefsWin

    width: 820
    height: 600
    minimumWidth: 640
    minimumHeight: 480
    title: "Preferences"
    showMaximize: false
    modality: Qt.ApplicationModal

    property bool _loading: false
    // Edits not saved yet, by setting key, and those on their way to be.
    property var _values: ({})
    property var _sent: ({})
    property string _status: ""
    property bool _failed: false
    // Bumped on every edit and reload, so bindings that read value() update.
    property int revision: 0
    readonly property string profileCode: prefsWin.value("performance.profile", "")
        || prefsWin.saved("performance.recommended", "") || "light"
    readonly property bool customProfile: prefsWin.profileCode === "custom"

    readonly property var sections: [
        { name: "General", icon: "settings" },
        { name: "Performance", icon: "speed" },
        { name: "Transcription", icon: "mic" },
        { name: "Translation", icon: "globe" },
        { name: "Transliteration", icon: "characters" },
        { name: "Dubbing", icon: "speaker" },
        { name: "Subtitles", icon: "captions" },
        { name: "Updates", icon: "sync" },
        { name: "Logs", icon: "info" }
    ]

    Component.onCompleted: prefsWin.loadValues()
    onClosing: {
        prefsWin._flush()
        prefsWin.destroy()
    }

    Connections {
        target: prefsController
        function onSettingsChanged() { prefsWin.loadValues() }
        function onSaveFinished(success, error) {
            // What was sent is saved now, or is dropped, unless it was edited again meanwhile.
            for (var key in prefsWin._sent) {
                if (prefsWin._values[key] === prefsWin._sent[key]) delete prefsWin._values[key]
            }
            prefsWin._sent = ({})
            prefsWin._status = success ? "Saved." : "Couldn't save: " + error
            prefsWin._failed = !success
            statusClear.restart()
            prefsWin.loadValues()
        }
    }

    // Edits made close together (a spin box's arrow held down) are saved once.
    Timer {
        id: saveTimer
        interval: 300
        onTriggered: prefsWin._flush()
    }
    Timer {
        id: statusClear
        interval: 4000
        onTriggered: if (!prefsWin._failed) prefsWin._status = ""
    }

    Shortcut { sequence: "Escape"; onActivated: prefsWin.close() }

    // ── Value plumbing ─────────────────────────────────────────────────────

    // Read a dotted key from the saved settings.
    function saved(key, fallback) {
        var node = prefsController.settings
        var parts = key.split(".")
        for (var i = 0; i < parts.length; i++) {
            if (node === undefined || node === null) return fallback
            node = node[parts[i]]
        }
        return node === undefined || node === null ? fallback : node
    }

    // Save an edited value; controls call this from their change handlers.
    function set(key, value) {
        if (prefsWin._loading) return
        prefsWin._values[key] = value
        prefsWin.revision++
        saveTimer.restart()
    }

    function _flush() {
        saveTimer.stop()
        if (Object.keys(prefsWin._values).length === 0) return
        prefsWin._sent = Object.assign({}, prefsWin._values)
        prefsController.saveSettings(prefsWin._sent)
    }

    // Keep at least one default subtitle format: the last one stays on.
    function setFormat(code, on) {
        var others = ["srt", "vtt", "ass", "sbv", "lrc"].filter(other => other !== code)
        if (on || others.some(other => prefsWin.value("output." + other, false))) {
            prefsWin.set("output." + code, on)
            return
        }
        prefsWin._status = "Keep at least one format."
        prefsWin._failed = false
        statusClear.restart()
        formatRepeater.model = prefsWin.formatModel()
    }

    function value(key, fallback) {
        void prefsWin.revision
        return key in prefsWin._values ? prefsWin._values[key] : prefsWin.saved(key, fallback)
    }

    // The model settings the Performance page summarizes, as edited so far.
    function modelChoices() {
        var keys = ["model.name", "translation.engine", "transliteration.engine", "dubbing.mode", "dubbing.quality"]
        var choices = {}
        for (var i = 0; i < keys.length; i++) choices[keys[i]] = prefsWin.value(keys[i], "auto")
        return choices
    }

    function loadValues() {
        prefsWin._loading = true
        themeCombo.selectCode(prefsWin.value("ui.theme", "system"))
        languageCombo.selectCode(prefsWin.value("transcription.language", "") || "")
        deviceCombo.selectCode(prefsWin.value("model.device", "auto"))
        keepResponsiveSwitch.checked = prefsWin.value("performance.keep_responsive", true)
        vadSwitch.checked = prefsWin.value("transcription.vad_filter", true)
        sourceCombo.selectCode(prefsWin.value("translation.source_lang", "auto"))
        targetCombo.selectCode(prefsWin.value("translation.target_lang", "en"))
        translitSourceCombo.selectCode(prefsWin.value("transliteration.source", "roman"))
        translitTargetCombo.selectCode(prefsWin.value("transliteration.target", "ur"))
        speakersCombo.selectCode(prefsWin.value("dubbing.speakers", "auto"))
        speedupSpin.value = Math.round(prefsWin.value("dubbing.max_speedup", 1.35) * 100)
        dubOutputCombo.selectCode(prefsWin.value("dubbing.output", "track"))
        defaultTrackSwitch.checked = prefsWin.value("dubbing.default_track", false)
        dubDeviceCombo.selectCode(prefsWin.value("dubbing.device", "auto"))
        lineLengthSpin.value = prefsWin.value("output.max_line_length", 42)
        maxLinesSpin.value = prefsWin.value("output.max_lines", 2)
        outputDirField.folder = prefsWin.value("output.directory", "") || ""
        logsSwitch.checked = prefsWin.value("logging.enable_logs", true)
        logLevelCombo.selectCode(prefsWin.value("logging.log_level", "critical"))
        autoCheckSwitch.checked = prefsWin.value("updates.auto_check", true)
        autoInstallSwitch.checked = prefsWin.value("updates.auto_install", true)
        allowMeteredSwitch.checked = prefsWin.value("updates.allow_metered", false)
        formatRepeater.model = prefsWin.formatModel()
        prefsWin._loading = false
        prefsWin.revision++
    }

    // "Last checked 17 Nov 2026 10:42", or "" before the first check.
    function lastChecked() {
        var ms = updateController.lastCheckedMs
        return ms > 0 ? "Last checked " + new Date(ms).toLocaleString(Qt.locale(), Locale.ShortFormat) : ""
    }

    // Every model choice and the voice cloning quality back to Automatic, so the profile decides again.
    function useAutomaticModels() {
        var keys = ["model.name", "translation.engine", "transliteration.engine", "dubbing.mode", "dubbing.quality"]
        for (var i = 0; i < keys.length; i++) prefsWin.set(keys[i], "auto")
    }

    function formatModel() {
        return [
            { code: "srt", label: "SRT", on: prefsWin.value("output.srt", true) },
            { code: "vtt", label: "VTT", on: prefsWin.value("output.vtt", false) },
            { code: "ass", label: "ASS", on: prefsWin.value("output.ass", false) },
            { code: "sbv", label: "SBV", on: prefsWin.value("output.sbv", false) },
            { code: "lrc", label: "LRC", on: prefsWin.value("output.lrc", false) }
        ]
    }

    AppDialog {
        id: resetDialog
        title: "Reset all preferences?"
        standardButtons: Dialog.Reset | Dialog.Cancel
        defaultButton: Dialog.Cancel
        Text {
            textFormat: Text.PlainText
            width: 340
            text: "Downloaded models are not affected."
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            color: Theme.text
        }
        onReset: {
            prefsWin._values = ({})
            prefsController.resetDefaults()
            appController.applyTheme("system")
            resetDialog.close()
        }
    }

    // ── Layout ─────────────────────────────────────────────────────────────

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // Section navigation (Up/Down to move, Tab to the content). The Control holds the focus,
            // so the ring shows only when it came from the keyboard.
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: 200
                // Mica shows behind the sections, as behind the main window's navigation pane.
                color: prefsWin.mica ? "transparent" : Theme.surfaceAlt

                Control {
                    id: navBox
                    anchors.fill: parent
                    padding: Theme.spaceSm
                    focus: true
                    focusPolicy: Qt.TabFocus
                    Accessible.role: Accessible.PageTabList
                    Accessible.name: "Preference sections"
                    // The arrow keys are keyboard use too, so they bring up the ring.
                    Keys.onUpPressed: {
                        nav.decrementCurrentIndex()
                        navBox.focusReason = Qt.TabFocusReason
                        navBox.Accessible.announce(prefsWin.sections[nav.currentIndex].name)
                    }
                    Keys.onDownPressed: {
                        nav.incrementCurrentIndex()
                        navBox.focusReason = Qt.TabFocusReason
                        navBox.Accessible.announce(prefsWin.sections[nav.currentIndex].name)
                    }

                    contentItem: ListView {
                        id: nav
                        objectName: "prefsNav"
                        model: prefsWin.sections
                        spacing: 2
                        interactive: false

                        delegate: ItemDelegate {
                            id: navItem
                            required property var modelData
                            required property int index
                            width: ListView.view.width
                            height: 38
                            focusPolicy: Qt.NoFocus
                            hoverEnabled: true
                            highlighted: ListView.isCurrentItem
                            onClicked: {
                                nav.currentIndex = navItem.index
                                navBox.forceActiveFocus(Qt.MouseFocusReason)
                            }
                            Accessible.name: navItem.modelData.name
                            Accessible.role: Accessible.PageTab
                            Accessible.selectable: true
                            Accessible.selected: navItem.highlighted

                            contentItem: RowLayout {
                                spacing: Theme.spaceSm
                                // In the title's color, filled for the chosen section, and answering
                                // the pointer like a button's icon.
                                MotionIcon {
                                    name: navItem.modelData.icon
                                    size: Theme.iconLg
                                    color: Theme.text
                                    selectable: true
                                    selected: navItem.highlighted
                                    hovered: navItem.hovered
                                    down: navItem.down
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: navItem.modelData.name
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontBody
                                    font.weight: navItem.highlighted ? Font.DemiBold : Font.Normal
                                    color: Theme.text
                                    elide: Text.ElideRight
                                }
                            }
                            // As the main window's navigation pane: the section in view and the one
                            // under the pointer fill lightly, the section in view has the accent
                            // mark, and the keyboard's ring shows on it.
                            background: Rectangle {
                                radius: Theme.radius
                                color: navItem.highlighted || navItem.hovered ? Theme.hoverLayer : "transparent"
                                border.width: Theme.focusRingWidth
                                border.color: navBox.visualFocus && navItem.highlighted ? Theme.focusRing : "transparent"
                                Behavior on color { ColorAnimation { duration: Theme.motionFast; easing.type: Theme.easeOut } }
                                Rectangle {
                                    visible: navItem.highlighted
                                    x: 0
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 3
                                    height: 16
                                    radius: 1.5
                                    color: Theme.accentFill
                                }
                            }
                        }
                    }
                }
            }

            Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: Theme.border }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: nav.currentIndex

                // General
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Appearance"
                        SettingRow {
                            label: "App theme"
                            fillControl: true
                            StyledComboBox {
                                id: themeCombo
                                Layout.fillWidth: true
                                accessibleName: "App theme"
                                model: prefsController.themeOptions
                                onActivated: {
                                    prefsWin.set("ui.theme", currentValue)
                                    appController.applyTheme(currentValue)
                                }
                            }
                        }
                    }
                }

                // Performance
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "This PC"
                        FormRow {
                            label: "Hardware"
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: performanceController.detecting ? "Measuring..."
                                    : (prefsWin.saved("performance.hardware", "") || "Not measured yet")
                                wrapMode: Text.WordWrap
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontBody
                                color: Theme.text
                            }
                            AppButton {
                                text: "Detect again"
                                iconName: "sync"
                                enabled: !performanceController.detecting
                                onClicked: performanceController.detect()
                            }
                        }
                        SettingRow {
                            label: "Keep the PC responsive"
                            hint: "Leaves a processor thread free for Windows."
                            AppSwitch {
                                id: keepResponsiveSwitch
                                onToggled: prefsWin.set("performance.keep_responsive", checked)
                                accessibleName: "Keep the PC responsive"
                            }
                        }
                    }
                    Card {
                        Layout.fillWidth: true
                        title: "Performance profile"
                        description: "Which models Automatic uses."
                        SettingRow {
                            label: "Profile"
                            hint: {
                                var code = prefsWin.profileCode
                                var info = performanceController.profileOptions.find(p => p.code === code) || ({ hint: "" })
                                var recommended = prefsWin.saved("performance.recommended", "")
                                return info.hint + (code && code === recommended ? " Recommended for this PC." : "")
                            }
                            fillControl: true
                            StyledComboBox {
                                id: profileCombo
                                Layout.fillWidth: true
                                accessibleName: "Performance profile"
                                model: performanceController.profileOptions
                                value: prefsWin.profileCode
                                onActivated: prefsWin.set("performance.profile", currentValue)
                            }
                        }
                        // A preset profile: what each feature runs with.
                        Repeater {
                            model: prefsWin.customProfile ? [] : prefsController.profileSummary(prefsWin.profileCode, prefsWin.modelChoices())
                            delegate: FormRow {
                                required property var modelData
                                label: modelData.feature
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    // On the label's line: FormRow lowers its label to centre it on a control.
                                    Layout.topMargin: Theme.spaceSm
                                    text: modelData.choice
                                    wrapMode: Text.WordWrap
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fontBody
                                    color: Theme.textMuted
                                }
                            }
                        }
                        // Custom: every feature's model, chosen here. Each picker edits the same
                        // setting as the matching page, and Automatic follows this PC's recommendation.
                        Repeater {
                            id: customPickers
                            readonly property var automatic: { void prefsController.settings; return prefsController.profileSummary("custom", {}) }
                            model: prefsWin.customProfile ? [
                                { feature: "Subtitle generation", key: "model.name", options: prefsController.modelOptions },
                                { feature: "Translation", key: "translation.engine", options: prefsController.translationEngineOptions },
                                { feature: "Transliteration", key: "transliteration.engine", options: prefsController.translitEngineOptions },
                                { feature: "Dubbing", key: "dubbing.mode", options: prefsController.dubModeOptions }
                            ] : []
                            delegate: SettingRow {
                                id: customRow
                                required property var modelData
                                required property int index
                                label: customRow.modelData.feature
                                hint: "Automatic: " + (customPickers.automatic[customRow.index] || { choice: "" }).choice
                                fillControl: true
                                StyledComboBox {
                                    Layout.fillWidth: true
                                    accessibleName: customRow.modelData.feature + " model"
                                    model: customRow.modelData.options
                                    value: prefsWin.value(customRow.modelData.key, "auto")
                                    onActivated: prefsWin.set(customRow.modelData.key, currentValue)
                                }
                            }
                        }
                        SettingRow {
                            visible: prefsWin.customProfile
                            label: "Voice cloning quality"
                            hint: (prefsController.dubQualityOptions.find(q => q.code === prefsWin.value("dubbing.quality", "auto")) || { hint: "" }).hint
                            fillControl: true
                            StyledComboBox {
                                Layout.fillWidth: true
                                accessibleName: "Voice cloning quality"
                                model: prefsController.dubQualityOptions
                                value: prefsWin.value("dubbing.quality", "auto")
                                onActivated: prefsWin.set("dubbing.quality", currentValue)
                            }
                        }
                        SettingRow {
                            label: ""
                            AppButton {
                                text: "Use Automatic for every model"
                                onClicked: prefsWin.useAutomaticModels()
                            }
                        }
                    }
                }

                // Transcription
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Transcription"
                        description: "For the Generate tab and new workflow steps."
                        SettingRow {
                            label: "Model"
                            fillControl: true
                            StyledComboBox {
                                id: modelCombo
                                Layout.fillWidth: true
                                accessibleName: "Default model"
                                model: prefsController.modelOptions
                                value: prefsWin.value("model.name", "auto")
                                onActivated: prefsWin.set("model.name", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Spoken language"
                            fillControl: true
                            StyledComboBox {
                                id: languageCombo
                                Layout.fillWidth: true
                                accessibleName: "Default spoken language"
                                model: prefsController.languageOptions
                                onActivated: prefsWin.set("transcription.language", currentValue || null)
                            }
                        }
                    }
                    Card {
                        Layout.fillWidth: true
                        title: "Performance"
                        SettingRow {
                            label: "Run on"
                            hint: "Automatic uses an NVIDIA GPU when it is faster."
                            fillControl: true
                            StyledComboBox {
                                id: deviceCombo
                                Layout.fillWidth: true
                                accessibleName: "Compute device"
                                model: prefsController.deviceOptions
                                onActivated: prefsWin.set("model.device", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Skip silence and music"
                            hint: "Turn off if quiet speech is missed."
                            AppSwitch {
                                id: vadSwitch
                                onToggled: prefsWin.set("transcription.vad_filter", checked)
                                accessibleName: "Skip silence and music"
                            }
                        }
                    }
                }

                // Translation
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Translation"
                        description: "For the Translate tab and new workflow steps."
                        SettingRow {
                            label: "Translation model"
                            hint: (prefsController.translationEngineOptions[translationEngineCombo.currentIndex] || { hint: "" }).hint
                            fillControl: true
                            StyledComboBox {
                                id: translationEngineCombo
                                Layout.fillWidth: true
                                accessibleName: "Default translation model"
                                model: prefsController.translationEngineOptions
                                value: prefsWin.value("translation.engine", "auto")
                                onActivated: prefsWin.set("translation.engine", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Translate from"
                            hint: "Detect reads names such as movie_en.srt."
                            fillControl: true
                            StyledComboBox {
                                id: sourceCombo
                                Layout.fillWidth: true
                                accessibleName: "Default source language"
                                model: prefsController.sourceOptions
                                onActivated: prefsWin.set("translation.source_lang", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Translate to"
                            fillControl: true
                            StyledComboBox {
                                id: targetCombo
                                Layout.fillWidth: true
                                accessibleName: "Default translation language"
                                model: prefsController.targetOptions
                                onActivated: prefsWin.set("translation.target_lang", currentValue)
                            }
                        }
                    }
                }

                // Transliteration
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Transliteration"
                        description: "For the Transliterate tab and new workflow steps."
                        SettingRow {
                            label: "From"
                            fillControl: true
                            StyledComboBox {
                                id: translitSourceCombo
                                Layout.fillWidth: true
                                accessibleName: "Default source script"
                                model: prefsController.translitSourceOptions
                                onActivated: prefsWin.set("transliteration.source", currentValue)
                            }
                        }
                        SettingRow {
                            label: "To"
                            fillControl: true
                            StyledComboBox {
                                id: translitTargetCombo
                                Layout.fillWidth: true
                                accessibleName: "Default target script"
                                model: prefsController.translitSchemeOptions
                                onActivated: prefsWin.set("transliteration.target", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Engine"
                            hint: "Neural is more natural, with a larger download."
                            fillControl: true
                            StyledComboBox {
                                id: translitEngineCombo
                                Layout.fillWidth: true
                                accessibleName: "Default transliteration engine"
                                model: prefsController.translitEngineOptions
                                value: prefsWin.value("transliteration.engine", "auto")
                                onActivated: prefsWin.set("transliteration.engine", currentValue)
                            }
                        }
                    }
                }

                // Dubbing
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Dubbing"
                        description: "For the Dub tab and new workflow steps."
                        SettingRow {
                            label: "Voices"
                            hint: dubModeCombo.currentIndex >= 0 ? prefsController.dubModeOptions[dubModeCombo.currentIndex].hint : ""
                            fillControl: true
                            StyledComboBox {
                                id: dubModeCombo
                                Layout.fillWidth: true
                                accessibleName: "Default dubbing voices"
                                model: prefsController.dubModeOptions
                                value: prefsWin.value("dubbing.mode", "auto")
                                onActivated: prefsWin.set("dubbing.mode", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Speakers"
                            hint: "For voice cloning."
                            fillControl: true
                            StyledComboBox {
                                id: speakersCombo
                                Layout.fillWidth: true
                                accessibleName: "Speakers"
                                model: prefsController.speakerOptions
                                onActivated: prefsWin.set("dubbing.speakers", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Fastest speech"
                            hint: "For lines that don't fit their time."
                            StyledSpinBox {
                                id: speedupSpin
                                from: Math.round(prefsController.speedupRange[0] * 100)
                                to: Math.round(prefsController.speedupRange[1] * 100)
                                stepSize: 5
                                textFromValue: (value, locale) => (value / 100).toFixed(2) + "x"
                                valueFromText: (text, locale) => Math.round(parseFloat(text) * 100)
                                onValueModified: prefsWin.set("dubbing.max_speedup", value / 100)
                                Accessible.name: "Fastest speech"
                            }
                        }
                        SettingRow {
                            label: "Save the dub as"
                            fillControl: true
                            StyledComboBox {
                                id: dubOutputCombo
                                Layout.fillWidth: true
                                accessibleName: "Save the dub as"
                                model: prefsController.dubOutputOptions
                                onActivated: prefsWin.set("dubbing.output", currentValue)
                            }
                        }
                        SettingRow {
                            label: "Play the dub by default"
                            hint: "The original stays selectable."
                            AppSwitch {
                                id: defaultTrackSwitch
                                onToggled: prefsWin.set("dubbing.default_track", checked)
                                accessibleName: "Play the dub by default"
                            }
                        }
                        SettingRow {
                            label: "Run on"
                            hint: "Automatic finds the fastest."
                            fillControl: true
                            StyledComboBox {
                                id: dubDeviceCombo
                                Layout.fillWidth: true
                                accessibleName: "Dubbing device"
                                model: prefsController.dubDeviceOptions
                                onActivated: prefsWin.set("dubbing.device", currentValue)
                            }
                        }
                    }
                }

                // Subtitles
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Formats"
                        Flow {
                            Layout.fillWidth: true
                            spacing: Theme.spaceSm
                            Repeater {
                                id: formatRepeater
                                delegate: FormatChip {
                                    required property var modelData
                                    text: modelData.label
                                    checked: modelData.on
                                    onToggled: prefsWin.setFormat(modelData.code, checked)
                                }
                            }
                        }
                    }
                    Card {
                        Layout.fillWidth: true
                        title: "Line layout"
                        SettingRow {
                            label: "Characters per line"
                            hint: "42 is the broadcast standard."
                            StyledSpinBox {
                                id: lineLengthSpin
                                from: prefsController.lineLengthRange[0]
                                to: prefsController.lineLengthRange[1]
                                onValueModified: prefsWin.set("output.max_line_length", value)
                                Accessible.name: "Characters per line"
                            }
                        }
                        SettingRow {
                            label: "Lines per subtitle"
                            StyledSpinBox {
                                id: maxLinesSpin
                                from: prefsController.maxLinesRange[0]
                                to: prefsController.maxLinesRange[1]
                                onValueModified: prefsWin.set("output.max_lines", value)
                                Accessible.name: "Lines per subtitle"
                            }
                        }
                    }
                    Card {
                        Layout.fillWidth: true
                        title: "Save location"
                        // The same folder box as each tab's Output card.
                        FormRow {
                            label: "Folder"
                            FolderField {
                                id: outputDirField
                                dialogTitle: "Default folder for subtitle files"
                                accessibleName: "Default folder"
                                onPicked: folder => {
                                    var path = appController.localPath(folder.toString())
                                    outputDirField.folder = path
                                    prefsWin.set("output.directory", path)
                                }
                                onCleared: {
                                    outputDirField.folder = ""
                                    prefsWin.set("output.directory", "")
                                }
                            }
                        }
                    }
                }

                // Updates
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Updates"
                        description: updateController.canSelfUpdate
                            ? "Only the app's name and version are sent to GitHub."
                            : "This copy can't update itself. It links to new versions."
                        SettingRow {
                            label: "Check automatically"
                            AppSwitch {
                                id: autoCheckSwitch
                                accessibleName: "Check for updates automatically"
                                onToggled: prefsWin.set("updates.auto_check", checked)
                            }
                        }
                        SettingRow {
                            visible: updateController.canSelfUpdate
                            label: "Install automatically"
                            hint: updateController.needsApproval ? "When you close the app, after Windows asks for approval."
                                                                 : "When you close the app."
                            AppSwitch {
                                id: autoInstallSwitch
                                accessibleName: "Install updates automatically"
                                onToggled: prefsWin.set("updates.auto_install", checked)
                            }
                        }
                        // Only automatic downloads wait; with installs off, nothing downloads on its own.
                        SettingRow {
                            visible: updateController.canSelfUpdate
                            enabled: autoInstallSwitch.checked
                            label: "Update on metered connections"
                            AppSwitch {
                                id: allowMeteredSwitch
                                accessibleName: "Update on metered connections"
                                onToggled: prefsWin.set("updates.allow_metered", checked)
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Theme.spaceMd
                            UpdateButton {
                                id: updateButton
                                controller: updateController
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    visible: text !== ""
                                    text: [updateController.message, updateButton.waitText].filter(line => line.length > 0).join("\n")
                                    font.family: Theme.fontFamilySmall
                                    font.pixelSize: Theme.fontCaption
                                    color: updateController.status === "error" ? Theme.danger : Theme.text
                                    wrapMode: Text.WordWrap
                                    Accessible.role: Accessible.StaticText
                                    Accessible.name: text
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    visible: text !== ""
                                    text: prefsWin.lastChecked()
                                    font.family: Theme.fontFamilySmall
                                    font.pixelSize: Theme.fontCaption
                                    color: Theme.textMuted
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                }

                // Logs
                Page {
                    Card {
                        Layout.fillWidth: true
                        title: "Logs"
                        description: "Logs stay on this PC."
                        trailing: AppSwitch {
                            id: logsSwitch
                            onToggled: prefsWin.set("logging.enable_logs", checked)
                            accessibleName: "Write log files"
                        }
                        SettingRow {
                            label: "What to log"
                            enabled: logsSwitch.checked
                            fillControl: true
                            StyledComboBox {
                                id: logLevelCombo
                                Layout.fillWidth: true
                                accessibleName: "Log detail"
                                model: prefsController.logLevelOptions
                                onActivated: prefsWin.set("logging.log_level", currentValue)
                            }
                        }
                        RowLayout {
                            spacing: Theme.spaceSm
                            AppButton {
                                text: "Open logs folder"
                                iconName: "folderOpen"
                                onClicked: appController.openLogsFolder()
                            }
                            AppButton {
                                kind: "danger"
                                text: "Clear logs"
                                iconName: "delete"
                                onClicked: clearedText.text = appController.clearLogs() ? "Logs cleared." : "Couldn't clear the logs."
                            }
                            Text {
                                id: clearedText
                                textFormat: Text.PlainText
                                font.family: Theme.fontFamilySmall
                                font.pixelSize: Theme.fontCaption
                                color: Theme.textMuted
                            }
                        }
                    }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

        // Footer
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Theme.spaceMd
            Layout.leftMargin: Theme.spaceLg
            Layout.rightMargin: Theme.spaceLg
            spacing: Theme.spaceSm

            AppButton {
                kind: "ghost"
                text: "Reset to defaults..."
                onClicked: resetDialog.open()
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: prefsWin._status || "Changes are saved as you make them."
                font.family: Theme.fontFamilySmall
                font.pixelSize: Theme.fontCaption
                color: prefsWin._failed && prefsWin._status ? Theme.danger : Theme.textMuted
                wrapMode: Text.WordWrap
                Accessible.role: Accessible.StaticText
                Accessible.name: text
            }
            AppButton {
                kind: "primary"
                text: "Close"
                onClicked: prefsWin.close()
            }
        }
    }

    // A scrollable column of cards for one preferences section. A Flickable whose bar sits in the
    // cards' margin (wider than Theme.scrollLane), not a ScrollView, so the cards' width never
    // depends on whether the bar shows; FocusScroll scrolls to the control Tab moves to.
    component Page: Flickable {
        id: page
        default property alias cards: column.data
        contentWidth: width
        contentHeight: column.implicitHeight + 2 * Theme.spaceLg
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: AppScrollBar {}

        FocusScroll { flickable: page }

        // Capped in a wide window, so labels and their controls stay close.
        ColumnLayout {
            id: column
            x: Theme.spaceXl
            y: Theme.spaceLg
            width: Math.min(page.width - 2 * Theme.spaceXl, 760)
            spacing: Theme.spaceLg
        }
    }
}
