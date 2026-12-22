// qmllint disable unqualified
import QtQuick
import QtQuick.Layouts

// Where results are saved, plus the subtitle formats for tabs that write subtitles.
// `options` holds formats and output_dir; edits come back through the two signals.
Card {
    id: card

    property var options: ({})
    property bool showFormats: true
    property string namingExample: "movie.srt"

    signal optionChanged(string key, var value)
    signal formatToggled(string code, bool enabled)

    readonly property var _formats: card.options.formats || []
    readonly property string _folder: card.options.output_dir || ""

    title: "Output"
    description: "Named like " + card.namingExample
    iconName: "page"

    FormRow {
        label: "Formats"
        hint: card._formats.length > 0 ? "" : "Select at least one format."
        visible: card.showFormats
        Flow {
            Layout.fillWidth: true
            spacing: Theme.spaceSm
            Repeater {
                model: [
                    { code: "srt", label: "SRT", info: "SubRip, works almost everywhere" },
                    { code: "vtt", label: "VTT", info: "WebVTT, for web players and HTML5 video" },
                    { code: "ass", label: "ASS", info: "Advanced SubStation Alpha, styled subtitles" },
                    { code: "sbv", label: "SBV", info: "YouTube subtitle format" },
                    { code: "lrc", label: "LRC", info: "Lyrics format, start times only" }
                ]
                delegate: FormatChip {
                    required property var modelData
                    text: modelData.label
                    description: modelData.info
                    checked: card._formats.indexOf(modelData.code) >= 0
                    onToggled: card.formatToggled(modelData.code, checked)
                }
            }
        }
    }

    FormRow {
        label: "Save to"
        FolderField {
            folder: card._folder
            dialogTitle: "Choose where results are saved"
            accessibleName: "Save to"
            onPicked: folder => card.optionChanged("output_dir", folder.toString())
            onCleared: card.optionChanged("output_dir", "")
        }
    }
}
