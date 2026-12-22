// qmllint disable unqualified
import QtQuick
import QtQuick.Layouts
import "../components"

// Dubbing options for the Dub tab and dub workflow steps.
ColumnLayout {
    id: root

    property var options: ({})
    // The Dub tab dubs into a chosen language, translating first when the speech or subtitle is
    // in another; a workflow step speaks its input's text, in its language unless one is chosen.
    property bool forTab: false
    signal optionChanged(string key, var value)

    readonly property string mode: root.options.mode || "auto"
    // The engine the mode runs with on this PC's profile (Automatic resolves to one).
    readonly property string resolvedMode: prefsController.resolvedDubMode(root.mode, prefsController.settings)
    readonly property bool cloning: root.resolvedMode === "omnivoice" || root.resolvedMode === "xtts"
    readonly property var modeInfo: prefsController.dubModeOptions.find(m => m.code === root.mode) || ({ hint: "" })
    readonly property string automatic: prefsController.automaticChoice("dub", root.options, prefsController.settings)
    readonly property var voiceList: dubController.voiceOptions(root.mode, root.options.language || "auto")

    spacing: Theme.spaceLg

    function voiceReadiness(readiness) {
        var result = {}
        for (var i = 0; i < root.voiceList.length; i++) {
            var id = modelsController.voiceAssetId(root.mode, root.voiceList[i].code, prefsController.profile)
            if (id && readiness[id] !== undefined) result[root.voiceList[i].code] = readiness[id]
        }
        return result
    }

    function modeReadiness(readiness) {
        var result = {}
        var modes = ["auto", "omnivoice", "xtts", "kokoro"]
        for (var i = 0; i < modes.length; i++) {
            var ready = readiness[modelsController.voiceAssetId(modes[i], "", prefsController.profile)]
            if (ready !== undefined) result[modes[i]] = ready
        }
        return result
    }

    Card {
        Layout.fillWidth: true
        title: "Voices"
        iconName: "speaker"

        FormRow {
            label: "Voices"
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Dubbing voices"
                model: prefsController.dubModeOptions
                value: root.mode
                readiness: root.modeReadiness(modelsController.readiness)
                onActivated: root.optionChanged("mode", currentValue)
            }
        }

        // The chosen mode's trade-offs, on a full-width line so the long text never squeezes
        // the label column.
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: root.modeInfo.hint + (root.automatic ? " On this PC: " + root.automatic + "." : "")
            font.family: Theme.fontFamilySmall
            font.pixelSize: Theme.fontCaption
            color: Theme.textMuted
            wrapMode: Text.WordWrap
        }

        LicenceBanner {
            model: prefsController.pendingLicence("dub", root.options, prefsController.settings)
        }

        SpokenLanguageRow {
            visible: root.forTab
            value: root.options.spoken_language || ""
            onChanged: value => root.optionChanged("spoken_language", value)
        }

        FormRow {
            label: root.forTab ? "Dub into" : "Speech language"
            hint: root.forTab
                ? (root.options.language === "auto"
                    ? "" : "Other languages are translated first.")
                : (root.options.language === "auto" ? "The language of the step's text." : "")
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: root.forTab ? "Dub into" : "Speech language"
                model: root.forTab
                    ? prefsController.targetOptions.concat([{ label: "Keep the spoken language", code: "auto" }])
                    : prefsController.dubLanguageOptions
                value: root.options.language
                onActivated: root.optionChanged("language", currentValue)
            }
        }

        FormRow {
            label: "Voice"
            visible: !root.cloning
            hint: root.options.language === "auto"
                ? "Choose a language to pick a voice."
                : ""
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Voice"
                model: root.voiceList
                value: root.options.voice
                readiness: root.voiceReadiness(modelsController.readiness)
                onActivated: root.optionChanged("voice", currentValue)
            }
        }

        FormRow {
            label: "Speakers"
            visible: root.cloning
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Speakers"
                model: prefsController.speakerOptions
                value: root.options.speakers
                onActivated: root.optionChanged("speakers", currentValue)
            }
        }

        FormRow {
            label: "Fastest speech"
            hint: "For lines that don't fit their time."
            StyledSpinBox {
                from: Math.round(prefsController.speedupRange[0] * 100)
                to: Math.round(prefsController.speedupRange[1] * 100)
                stepSize: 5
                value: Math.round((root.options.max_speedup || 1) * 100)
                textFromValue: (value, locale) => (value / 100).toFixed(2) + "x"
                valueFromText: (text, locale) => Math.round(parseFloat(text) * 100)
                onValueModified: root.optionChanged("max_speedup", value / 100)
                Accessible.name: "Fastest speech"
            }
            Item { Layout.fillWidth: true }
        }
    }

    Card {
        Layout.fillWidth: true
        title: "Result"
        iconName: "video"

        FormRow {
            label: "Save the dub as"
            hint: "A subtitle on its own becomes a WAV file."
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Save the dub as"
                model: prefsController.dubOutputOptions
                value: root.options.output
                onActivated: root.optionChanged("output", currentValue)
            }
        }

        FormRow {
            label: "Play the dub by default"
            hint: "The original stays selectable."
            visible: root.options.output === "track"
            AppSwitch {
                checked: !!root.options.default_track
                onToggled: root.optionChanged("default_track", checked)
                accessibleName: "Play the dub by default"
            }
            Item { Layout.fillWidth: true }
        }

        FormRow {
            label: "Run on"
            hint: "Automatic finds the fastest."
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Dubbing device"
                model: prefsController.dubDeviceOptions
                value: root.options.device
                onActivated: root.optionChanged("device", currentValue)
            }
        }
    }
}
