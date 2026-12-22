pragma ComponentBehavior: Bound
import QtQuick

// A window's page tabs: icon and label buttons on one accent highlight that slides to the chosen
// tab, while the others show their hover. `tabs` holds {text, icon}; `selected` fires for a click.
// `busyTabs` marks, by index, the tabs whose work is still running: a busy tab's icon becomes a
// turning sync arrow (still while motion is off), and screen readers hear "running" after its name.
// Screen readers hear a tab list with page tabs.
Item {
    id: nav

    property var tabs: []
    property int current: 0
    property var busyTabs: []

    signal selected(int index)

    readonly property Item _chosen: repeater.count > 0 && nav.current >= 0 ? repeater.itemAt(nav.current) : null
    // The highlight moves only once the tabs are laid out, so it doesn't slide in from the left at start.
    property bool _ready: false

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight
    Accessible.role: Accessible.PageTabList
    Component.onCompleted: Qt.callLater(() => nav._ready = true)

    Rectangle {
        x: nav._chosen ? nav._chosen.x : 0
        width: nav._chosen ? nav._chosen.width : 0
        height: nav.height
        visible: nav._chosen !== null
        radius: Theme.radius
        color: Theme.accentFill
        Behavior on x { enabled: nav._ready; NumberAnimation { duration: Theme.motionMedium; easing.type: Theme.easeOut } }
        Behavior on width { enabled: nav._ready; NumberAnimation { duration: Theme.motionMedium; easing.type: Theme.easeOut } }
    }

    Row {
        id: row
        spacing: Theme.spaceSm

        Repeater {
            id: repeater
            // By count, so a tab whose text changes (a running count, "Results (12)") updates in place
            // and keeps its hover and focus instead of every tab being made again.
            model: nav.tabs.length

            delegate: AppButton {
                id: tab
                required property int index
                readonly property var _tab: nav.tabs[tab.index] ?? ({})
                readonly property bool busy: nav.busyTabs[tab.index] === true

                // The busy arrow, in the tab's text color: light on the highlight.
                readonly property Component _busyIcon: Component {
                    Icon {
                        id: busyArrow
                        name: "sync"
                        size: Theme.iconMd
                        color: tab.onAccent ? Theme.textOnAccent : Theme.text
                        Behavior on color { ColorAnimation { duration: Theme.motionFast } }
                        // Distance-field text keeps the glyph sharp while it turns.
                        renderType: Text.QtRendering
                        RotationAnimator on rotation {
                            from: 0
                            to: 360
                            duration: 1200
                            loops: Animation.Infinite
                            running: Theme.motion
                            // Turning motion off mid-turn leaves the arrow upright, not tilted.
                            onStopped: busyArrow.rotation = 0
                        }
                    }
                }

                kind: "ghost"
                text: tab._tab.text ?? ""
                iconName: tab._tab.icon ?? ""
                iconComponent: tab.busy ? tab._busyIcon : null
                onAccent: nav.current === tab.index
                selectable: true
                Accessible.role: Accessible.PageTab
                Accessible.name: tab.text + (tab.busy ? ", running" : "")
                Accessible.checkable: true
                Accessible.checked: nav.current === tab.index
                onClicked: nav.selected(tab.index)
            }
        }
    }
}
