// qmllint disable unqualified
import QtQuick
import QtQuick.Layouts
import "../components"

// Transcription options for the Generate tab and generate workflow steps.
ColumnLayout {
    id: root

    property var options: ({})
    signal optionChanged(string key, var value)

    // What Automatic runs on this PC's profile ("" for a model chosen by hand).
    readonly property string automatic: prefsController.automaticChoice("generate", root.options, prefsController.settings)

    spacing: Theme.spaceLg

    function whisperReadiness(readiness) {
        var result = {}
        var models = prefsController.modelOptions
        for (var i = 0; i < models.length; i++) {
            var ready = readiness[modelsController.whisperAssetId(models[i].code, prefsController.profile)]
            if (ready !== undefined) result[models[i].code] = ready
        }
        return result
    }

    Card {
        Layout.fillWidth: true
        title: "Speech recognition"
        iconName: "mic"

        FormRow {
            label: "Model"
            hint: root.automatic ? "On this PC: " + root.automatic : "Larger is more accurate but slower."
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Transcription model"
                model: prefsController.modelOptions
                value: root.options.model_name
                readiness: root.whisperReadiness(modelsController.readiness)
                onActivated: root.optionChanged("model_name", currentValue)
            }
        }

        FormRow {
            label: "Spoken language"
            StyledComboBox {
                Layout.fillWidth: true
                accessibleName: "Spoken language"
                model: prefsController.languageOptions
                value: root.options.language || ""
                onActivated: root.optionChanged("language", currentValue)
            }
        }
    }
}
