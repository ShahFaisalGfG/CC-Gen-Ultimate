import QtQuick
import QtQuick.Layouts
import QtMultimedia

// A project's player: the original and the new version of one file behind one position, so switching
// between them goes on from the same moment. `caption` is drawn over the picture. The player keeps a
// file open while it is loaded, which stops Windows from replacing it: `locked` lets go of the new
// version while a run may write it.
ColumnLayout {
    id: stage

    property url originalUrl: ""
    property url newUrl: ""
    property bool hasVideo: true
    property bool locked: false
    property string caption: ""
    readonly property bool hasNew: stage.newUrl.toString().length > 0 && !stage.locked
    property bool showNew: true
    readonly property bool playingNew: stage.hasNew && stage.showNew
    readonly property bool playing: player.playbackState === MediaPlayer.PlayingState
    readonly property real position: player.position
    // A file was just given to the player, which goes on from here once it is loaded.
    property bool _opening: false
    property real _resumeAt: 0
    property bool _resumePlaying: false
    property string _error: ""

    function seek(ms) {
        player.position = Math.max(0, Math.min(player.duration || ms, ms))
    }
    function playFrom(ms) {
        stage.seek(ms)
        player.play()
    }
    function toggle() {
        if (stage.playing) player.pause()
        else player.play()
    }
    function pause() { player.pause() }

    readonly property url _wanted: stage.playingNew ? stage.newUrl : stage.originalUrl
    on_WantedChanged: stage._load()
    Component.onCompleted: stage._load()
    Component.onDestruction: player.source = ""
    // A page that is left goes quiet.
    onVisibleChanged: if (!stage.visible) player.pause()

    function _load() {
        if (player.source.toString() === stage._wanted.toString()) return
        var sameProject = player.source.toString().length > 0
        stage._resumeAt = sameProject ? player.position : 0
        stage._resumePlaying = sameProject && stage.playing
        stage._error = ""
        // Stopping reports the old file as loaded, so the new one counts as opening only after it.
        player.stop()
        stage._opening = true
        player.source = stage._wanted
    }

    spacing: Theme.spaceSm

    MediaPlayer {
        id: player
        videoOutput: picture
        audioOutput: AudioOutput { volume: volumeSlider.value; muted: muteButton.checked }
        onMediaStatusChanged: {
            if (player.mediaStatus !== MediaPlayer.LoadedMedia && player.mediaStatus !== MediaPlayer.BufferedMedia) return
            if (!stage._opening) return
            stage._opening = false
            // A dub added beside the original audio is the file's last track.
            if (stage.playingNew && player.audioTracks.length > 1) player.activeAudioTrack = player.audioTracks.length - 1
            // Paused, not stopped, so the picture shows and a seek moves it.
            if (stage._resumePlaying) player.play()
            else player.pause()
            if (stage._resumeAt > 0) player.position = stage._resumeAt
        }
        onErrorOccurred: stage._error = "This file can't be played here."
    }

    Rectangle {
        id: screen
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 120
        radius: Theme.radiusLarge
        color: stage.hasVideo ? Theme.videoBackdrop : Theme.surface
        border.width: stage.hasVideo ? 0 : 1
        border.color: Theme.border
        clip: true
        activeFocusOnTab: true
        Accessible.role: Accessible.Pane
        Accessible.name: "Player. Space plays and pauses."
        Keys.onSpacePressed: stage.toggle()
        Keys.onLeftPressed: stage.seek(player.position - 5000)
        Keys.onRightPressed: stage.seek(player.position + 5000)

        VideoOutput {
            id: picture
            anchors.fill: parent
            visible: stage.hasVideo
            fillMode: VideoOutput.PreserveAspectFit
        }
        Icon {
            anchors.centerIn: parent
            visible: !stage.hasVideo && stage._error.length === 0
            name: "audio"
            size: 40
            color: stage.playing ? Theme.accent : Theme.textMuted
        }
        Text {
            anchors.centerIn: parent
            width: parent.width - 2 * Theme.spaceLg
            visible: stage._error.length > 0
            textFormat: Text.PlainText
            text: stage._error
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontBody
            color: stage.hasVideo ? Theme.overlayText : Theme.text
        }
        Text {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: Theme.spaceMd
            visible: text.length > 0
            textFormat: Text.PlainText
            text: stage.caption
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Math.max(14, Math.round(screen.height / 16))
            font.weight: Font.DemiBold
            color: stage.hasVideo ? Theme.overlayText : Theme.text
            style: stage.hasVideo ? Text.Outline : Text.Normal
            styleColor: Theme.videoBackdrop
        }
        TapHandler { onTapped: { screen.forceActiveFocus(); stage.toggle() } }
        Rectangle {
            anchors.fill: parent
            radius: screen.radius
            color: "transparent"
            border.width: Theme.focusRingWidth
            border.color: Theme.focusRing
            visible: screen.activeFocus
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.spaceXs

        AppButton {
            kind: "ghost"
            compact: true
            iconName: stage.playing ? "pause" : "play"
            toolTipText: stage.playing ? "Pause" : "Play"
            onClicked: stage.toggle()
        }
        SeekBar {
            Layout.fillWidth: true
            position: player.position
            duration: player.duration
            seekable: player.seekable
            onSeek: ms => stage.seek(ms)
        }
        AppButton {
            id: muteButton
            kind: "ghost"
            compact: true
            checkable: true
            iconName: muteButton.checked ? "mute" : "volume"
            toolTipText: muteButton.checked ? "Unmute" : "Mute"
        }
        AppSlider {
            id: volumeSlider
            Layout.preferredWidth: 72
            visible: stage.width >= 380
            from: 0
            to: 1
            value: 0.8
            focusPolicy: Qt.TabFocus
            Accessible.name: "Volume"
        }
    }

    SegmentedChoice {
        Layout.alignment: Qt.AlignHCenter
        visible: stage.hasNew
        compact: true
        accessibleName: "Version to play"
        options: [{ label: "Original", code: "original" }, { label: "New", code: "new" }]
        value: stage.showNew ? "new" : "original"
        onActivated: code => stage.showNew = code === "new"
    }
}
