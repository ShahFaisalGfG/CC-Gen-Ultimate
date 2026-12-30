// qmllint disable unqualified
import QtQuick
import QtQuick.Layouts
import "../components"

// Transliteration options for a transliterate workflow step.
ColumnLayout {
    id: root

    property var options: ({})
    signal optionChanged(string key, var value)

    readonly property string neuralAsset: modelsController.neuralAssetId(root.options.source_scheme || "", root.options.target_scheme || "")
    // What Automatic runs on this PC's profile ("" for an engine chosen by hand).
    readonly property string automatic: prefsController.automaticChoice("transliterate", root.options, prefsController.settings)
    readonly property string resolvedEngine: prefsController.resolvedTranslitEngine(root.options, prefsController.settings)

    spacing: Theme.spaceLg

    Card {
        Layout.fillWidth: true
        title: "Transliteration"
        description: "Rewrites the text in another script."
        iconName: "characters"

        FormRow {
            label: "Scripts"
            hint: root.options.source_scheme === "auto"
                ? "Automatic follows the text's language." : ""
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Transliterate from script"
                model: prefsController.translitSourceOptions
                value: root.options.source_scheme
                onActivated: root.optionChanged("source_scheme", currentValue)
            }
            Icon { name: "chevronDown"; rotation: -90; size: 10; color: Theme.textMuted }
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Transliterate to script"
                model: prefsController.translitSchemeOptions
                value: root.options.target_scheme
                onActivated: root.optionChanged("target_scheme", currentValue)
            }
        }

        FormRow {
            label: "Engine"
            hint: root.automatic ? "On this PC: " + root.automatic
                : root.options.engine === "neural" && root.neuralAsset.length === 0
                ? "Neural converts Urdu and Roman Urdu, and Hindi or Punjabi to Urdu."
                : "Rule-based suits Urdu and Roman Urdu; Neural suits Hindi or Punjabi to Urdu."
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Transliteration engine"
                model: prefsController.translitEngineOptions
                value: root.options.engine
                readiness: {
                    var result = {}
                    var ready = modelsController.readiness[root.neuralAsset]
                    if (root.neuralAsset && ready !== undefined) result["neural"] = ready
                    if (root.automatic && root.resolvedEngine === "neural" && ready !== undefined) result["auto"] = ready
                    return result
                }
                onActivated: root.optionChanged("engine", currentValue)
            }
        }
    }
}
