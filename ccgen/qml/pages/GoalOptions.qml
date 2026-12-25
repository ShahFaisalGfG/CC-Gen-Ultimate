// qmllint disable unqualified
import QtQuick
import QtQuick.Layouts
import "../components"

// What a goal needs to know, for new files (Home) and for a project that exists: the one or two
// choices that matter first, everything else under More options. Edits come back as `optionChanged`.
ColumnLayout {
    id: root

    property string goal: "captions"
    property var options: ({})
    // The text comes from a subtitle whose language isn't known, so it has to be chosen.
    property bool needsTextLanguage: false
    // The language the result will be spoken in, when the options alone don't say ("Change voice").
    property string knownLanguage: ""
    property string licence: ""
    signal optionChanged(string key, var value)

    readonly property bool speaks: root.goal === "dub" || root.goal === "voice"
    readonly property string spokenIn: root.goal === "dub" ? root.options.target_language || ""
        : root.options.spoken_language || root.knownLanguage
    // Saved voices are part of the list, so it follows them.
    readonly property var voiceChoices: root.speaks && voicesController.savedVoices
        ? voicesController.choices(root.goal, root.spokenIn, false) : []

    spacing: Theme.spaceMd

    FormRow {
        label: "Subtitle language"
        visible: root.needsTextLanguage
        StyledComboBox {
            Layout.fillWidth: true
            accessibleName: "Subtitle language"
            model: prefsController.targetOptions
            placeholderText: "Choose a language"
            mustChoose: true
            value: root.options.spoken_language || ""
            onActivated: root.optionChanged("spoken_language", currentValue)
        }
    }
    FormRow {
        label: root.goal === "dub" ? "Dub into" : "Translate into"
        visible: root.goal === "translate" || root.goal === "dub"
        StyledComboBox {
            Layout.fillWidth: true
            accessibleName: root.goal === "dub" ? "Dub into" : "Translate into"
            model: prefsController.targetOptions
            value: root.options.target_language
            onActivated: root.optionChanged("target_language", currentValue)
        }
    }
    FormRow {
        label: "Write it in"
        visible: root.goal === "transliterate"
        StyledComboBox {
            Layout.fillWidth: true
            accessibleName: "Script to write it in"
            model: prefsController.translitSchemeOptions
            value: root.options.target_script
            onActivated: root.optionChanged("target_script", currentValue)
        }
    }
    FormRow {
        label: root.goal === "voice" ? "New voice" : "Voice"
        hint: root.goal === "voice" && root.spokenIn.length === 0 ? "Choose the spoken language to see its voices." : ""
        visible: root.speaks
        StyledComboBox {
            Layout.fillWidth: true
            accessibleName: root.goal === "voice" ? "New voice" : "Voice"
            model: root.voiceChoices
            placeholderText: "Choose a voice"
            mustChoose: root.goal === "voice"
            value: root.options.voice
            onActivated: root.optionChanged("voice", currentValue)
        }
    }
    LicenceBanner {
        model: root.licence
        // Kept in Settings, where the cloning voice can be changed again.
        onOpenVoiceChosen: prefsController.saveSettings({ "dubbing.mode": "zonos" })
    }
    FormRow {
        label: "Music and effects"
        visible: root.speaks
        SegmentedChoice {
            accessibleName: "Music and effects"
            options: prefsController.backgroundOptions
            value: root.options.background || "keep"
            onActivated: code => root.optionChanged("background", code)
        }
        Item { Layout.fillWidth: true }
    }

    Disclosure {
        Layout.fillWidth: true
        title: "More options"

        FormRow {
            label: "Spoken language"
            visible: !root.needsTextLanguage
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Spoken language"
                model: prefsController.languageOptions
                value: root.options.spoken_language || ""
                onActivated: root.optionChanged("spoken_language", currentValue)
            }
        }
        FormRow {
            label: "Written in"
            visible: root.goal === "transliterate"
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Script the text is in now"
                model: prefsController.translitSourceOptions
                value: root.options.source_script
                onActivated: root.optionChanged("source_script", currentValue)
            }
        }
        FormRow {
            label: "Check the text first"
            hint: "Stops before speaking, so you can correct it."
            visible: root.speaks
            AppSwitch {
                checked: !!root.options.review
                accessibleName: "Check the text before it is spoken"
                onToggled: root.optionChanged("review", checked)
            }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: "Speakers"
            visible: root.speaks
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Speakers"
                model: prefsController.speakerOptions
                value: root.options.speakers
                onActivated: root.optionChanged("speakers", currentValue)
            }
        }
        FormRow {
            label: "Audio"
            visible: root.speaks
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Audio"
                model: prefsController.dubOutputOptions
                value: root.options.audio
                onActivated: root.optionChanged("audio", currentValue)
            }
        }
        FormRow {
            label: "Subtitle formats"
            Flow {
                Layout.fillWidth: true
                spacing: Theme.spaceSm
                Repeater {
                    model: ["srt", "vtt", "ass", "sbv", "lrc"]
                    delegate: FormatChip {
                        required property string modelData
                        text: modelData.toUpperCase()
                        checked: (root.options.formats || []).indexOf(modelData) >= 0
                        onToggled: {
                            var kept = (root.options.formats || []).filter(code => code !== modelData)
                            root.optionChanged("formats", checked ? kept.concat([modelData]) : kept)
                        }
                    }
                }
            }
        }
        FormRow {
            label: "Save to"
            FolderField {
                folder: root.options.output_dir || ""
                dialogTitle: "Choose where results are saved"
                accessibleName: "Save to"
                onPicked: folder => root.optionChanged("output_dir", appController.localPath(folder.toString()))
                onCleared: root.optionChanged("output_dir", "")
            }
        }
    }
}
