pragma Singleton
import QtQuick

// Design tokens shared by every window, following the same structure as gfgRoyal Media Downloader,
// gfgLock, and gfgShield so the apps feel like one family; CC-Gen-Ultimate carries a blue accent.
// Colors keep at least a 4.5:1 contrast ratio for body and muted text against their surfaces in
// both themes (WCAG 2.1 AA).
QtObject {
    id: theme

    // Bound by every AppWindow to appController.currentTheme.
    property bool dark: false
    // Bound by every AppWindow to appController.animations: false while Windows' Animation effects
    // setting is off, which makes every duration below 0.
    property bool motion: true

    // ── Motion ───────────────────────────────────────────────────────────────
    // Windows 11's timings (Fluent's fast, normal, and slow), so a control answers at once and only
    // eases into its new look.
    readonly property int motionFast:   motion ? 83 : 0   // hover, press, and checked colors
    readonly property int motionMedium: motion ? 167 : 0  // fades: dialogs, toasts, check marks, pages
    readonly property int motionSlow:   motion ? 250 : 0  // larger changes: an icon turning, the nav pane
    // Moves and colors settle without overshoot; a scale springs a touch past its mark and back.
    readonly property int easeOut: Easing.OutCubic
    readonly property int easeSpring: Easing.OutBack
    // A pressed button sinks in a little; a button's icon grows under the pointer and squeezes when
    // pressed, or moves its own way (iconMotions). All of it stays still while motion is off.
    readonly property real pressScale:     motion ? 0.96 : 1.0
    readonly property real iconHoverScale: motion ? 1.12 : 1.0
    readonly property real iconPressScale: motion ? 0.86 : 1.0
    readonly property real nudge:          motion ? 2 : 0
    // How an icon answers the pointer, by name (see MotionIcon.qml); any other icon grows a little.
    // "dip" moves down, "right" slides right, "lift" moves up, "spin" turns half a turn, "turn" an
    // eighth, "quarter" a quarter, and "pulse" grows and springs back.
    readonly property var iconMotions: ({
        download: "dip", arrowDown: "dip",
        chevronRight: "right", openExternal: "right",
        arrowUp: "lift", folder: "lift", folderOpen: "lift",
        sync: "spin", refresh: "spin",
        settings: "turn", close: "quarter", cancel: "quarter", clear: "quarter",
        play: "pulse", pause: "pulse", stop: "pulse", mic: "pulse", speaker: "pulse"
    })

    // ── Surfaces ─────────────────────────────────────────────────────────────
    // Windows 11's neutral greys. On Windows 11 the window itself is Mica (ui/window_chrome.py) and
    // `background` only shows where Mica isn't available; cards, menus, and dialogs sit on it as
    // `surface`, and the page area as `layer` (a light wash over Mica, as WinUI's content area).
    readonly property color background:   dark ? "#202020" : "#f3f3f3"
    readonly property color layer:        dark ? "#4d3a3a3a" : "#80ffffff"
    readonly property color surface:      dark ? "#2b2b2b" : "#fbfbfb"
    readonly property color surfaceAlt:   dark ? "#323232" : "#f6f6f6"
    readonly property color surfaceHover: dark ? "#373737" : "#f0f0f0"
    readonly property color titleBar:     dark ? "#1c1c1c" : "#ebebeb"
    readonly property color border:       dark ? "#3d3d3d" : "#e2e2e2"
    readonly property color borderStrong: dark ? "#525252" : "#cbcbcb"
    // Windows 11's raised edge on buttons: a darker line along the bottom in the light theme, a
    // lighter one along the top in the dark theme; accent buttons take a stronger one.
    readonly property color controlEdge: dark ? "#14ffffff" : "#29000000"
    readonly property color accentEdge:  dark ? "#24ffffff" : "#66000000"
    // Outlines of text boxes, combo boxes, and switch tracks: at least 3:1 against surface and
    // surfaceHover (WCAG 1.4.11), where border is kept light for card edges and dividers.
    readonly property color inputBorder:  dark ? "#8b8b8b" : "#868686"

    // ── Text ─────────────────────────────────────────────────────────────────
    readonly property color text:      dark ? "#f3f3f3" : "#1b1b1b"
    readonly property color textMuted: dark ? "#c3c3c3" : "#5c5c5c"
    readonly property color textOnAccent: "#ffffff"

    // ── Accent and status (CC-Gen-Ultimate blue) ─────────────────────────────
    readonly property color accent:      dark ? "#5aa9ff" : "#0b62c4"
    readonly property color accentFill:  dark ? "#2a6fd6" : "#0b62c4"
    readonly property color accentHover: dark ? "#2563c9" : "#0a56ad"
    readonly property color accentPressed: dark ? "#1f55ad" : "#084a94"
    readonly property color accentSoft:  dark ? "#1b2c45" : "#e5effb"
    // A selected row (accentSoft) under the pointer; its status text keeps 4.5:1 on it.
    readonly property color selectedHover: dark ? "#20344f" : "#dbe8fa"
    readonly property color success:     dark ? "#4ac26b" : "#17733a"
    readonly property color successSoft: dark ? "#16301f" : "#e3f4e8"
    readonly property color danger:      dark ? "#ff6b63" : "#c62828"
    readonly property color dangerSoft:  dark ? "#3a1d1d" : "#fdecec"
    readonly property color dangerPressed: dark ? "#4d2424" : "#f9d4d4"
    // Hover and press drawn over any fill (a row, a checked button, a tinted card): a wash of the
    // text color, so a button shows its hover even on a row that is itself hovered.
    readonly property color hoverLayer:  dark ? "#17ffffff" : "#0f000000"
    readonly property color pressLayer:  dark ? "#29ffffff" : "#1f000000"
    // Scroll bars (AppScrollBar): a muted handle, stronger under the pointer and the accent while
    // dragged, over a faint track.
    readonly property color scrollHandle:      Qt.alpha(textMuted, 0.5)
    readonly property color scrollHandleHover: Qt.alpha(textMuted, 0.85)
    readonly property color scrollTrack:       hoverLayer
    readonly property color warning:     dark ? "#e0b341" : "#8a5a00"
    readonly property color warningSoft: dark ? "#332a16" : "#fbf2dd"
    readonly property color focusRing:   dark ? "#8cc4ff" : "#0b62c4"
    // Dims the window behind a dialog. Dark in both themes: a pale wash over the dark theme looks
    // like Windows fading out a frozen app.
    readonly property color scrim:       dark ? "#8c000000" : "#4d000000"
    // Highlights the window while files are dragged over it.
    readonly property color dropFill:    dark ? "#332a6fd6" : "#1a0b62c4"
    // The player's captions sit on the picture, so they are light in both themes; the stage behind the
    // picture outlines them, and is black in both. AppSlider's `light` draws a slider over video.
    readonly property color overlayText:   "#ffffff"
    readonly property color overlayAccent: "#8cc4ff"
    readonly property color videoBackdrop: "#000000"
    readonly property color trackOnDark:   "#4dffffff"
    // Tooltips (CcgenStyle/ToolTip.qml): a raised card in the window's own theme, as Windows 11 draws them.
    readonly property color toolTip:       dark ? "#2b303b" : "#ffffff"
    readonly property color toolTipBorder: dark ? "#4a5263" : "#c3c9d2"
    // Toasts (Toast.qml) and desktop notifications (NotificationCard.qml) use the same soft edge.
    readonly property color toolTipShadow: dark ? "#59000000" : "#1f000000"
    // The title bar's close button turns Windows red on hover in both themes.
    readonly property color closeHover:     "#c42b1c"
    readonly property color closeHoverText: "#ffffff"

    // ── Typography (pixel sizes) ─────────────────────────────────────────────
    // Windows 11's Segoe UI Variable in its optical sizes, as Windows draws its own text: Text for
    // body text, Small for captions and chips (open and sturdy at 10 to 12 px), Display for titles
    // (tighter at 18 px and up). Windows 10 has plain Segoe UI for all three, and Linux its
    // desktop's own font.
    readonly property bool _variableFont: Qt.fontFamilies().indexOf("Segoe UI Variable Text") >= 0
    readonly property bool _windows: Qt.platform.os === "windows"
    readonly property string _plainFont: _windows ? "Segoe UI" : Qt.application.font.family
    readonly property string fontFamily: _variableFont ? "Segoe UI Variable Text" : _plainFont
    readonly property string fontFamilySmall: _variableFont ? "Segoe UI Variable Small" : _plainFont
    readonly property string fontFamilyDisplay: _variableFont ? "Segoe UI Variable Display" : _plainFont
    readonly property string fontFamilyMono: !_windows ? "monospace"
        : Qt.fontFamilies().indexOf("Cascadia Mono") >= 0 ? "Cascadia Mono" : "Consolas"
    // Windows 11's type ramp: caption 12, body 14, subtitle, title.
    readonly property int fontCaption: 12
    readonly property int fontBody: 14
    readonly property int fontSubtitle: 16
    readonly property int fontTitle: 20
    // Between the facts of one line ("3 files  •  12 MB"); utils/helpers.py has the same for Python.
    readonly property string dot: "  •  "
    // The small label on a queued file's type badge (its extension).
    readonly property int fontBadge: 10

    // ── Spacing and shape ────────────────────────────────────────────────────
    readonly property int spaceXs: 4
    readonly property int spaceSm: 8
    readonly property int spaceMd: 12
    readonly property int spaceLg: 16
    readonly property int spaceXl: 24
    // Windows 11's corners: 4 on controls, 8 on cards, dialogs, and flyouts.
    readonly property int radius: 4
    readonly property int radiusLarge: 8
    readonly property int controlHeight: 34
    // A compact button: row actions, title bar actions, a queued file's language picker.
    readonly property int controlCompact: 28
    readonly property int focusRingWidth: 2
    readonly property int focusRingGap: 3

    // ── Rows ─────────────────────────────────────────────────────────────────
    // One rhythm for the queue: a file, and a file with text (a subtitle, or media paired with one)
    // that shows its language picker under the name. Each leads with a square type badge.
    readonly property int rowFile: 60
    readonly property int rowFileText: 96
    readonly property int fileBadge: 36

    // ── Scroll bars (AppScrollBar) ───────────────────────────────────────────
    // A handle this thin at rest and this wide under the pointer or while dragged, inside a small
    // inset, never shorter than scrollHandleMin; it fades out scrollIdle ms after the last scroll.
    readonly property int scrollBarThin: 6
    readonly property int scrollBarWidth: 10
    readonly property int scrollBarInset: 1
    readonly property int scrollHandleMin: 32
    readonly property int scrollIdle: 1000
    // The room every list and scrolling page keeps free on its right for the bar and a gap, so the bar
    // never covers a row, a card, or a button.
    readonly property int scrollLane: scrollBarWidth + 2 * scrollBarInset + spaceXs

    // ── Icon sizes (pixel sizes) ─────────────────────────────────────────────
    readonly property int iconXs: 10
    readonly property int iconSm: 12
    readonly property int iconMd: 14
    readonly property int iconLg: 16
    readonly property int iconXl: 28

    // A tooltip shown because a control took keyboard focus closes after this many ms, so it
    // can't cover the window while focus stays put. Hover tooltips stay until the pointer leaves.
    readonly property int focusTipTimeout: 5000

    // ── Icons (Segoe Fluent Icons on Windows 11, MDL2 Assets on Windows 10) ──
    readonly property bool segoeIcons: _windows
    readonly property string iconFont: Qt.fontFamilies().indexOf("Segoe Fluent Icons") >= 0
        ? "Segoe Fluent Icons" : "Segoe MDL2 Assets"
    readonly property var icons: ({
        add: "",
        folder: "",
        folderOpen: "",
        remove: "",
        delete: "",
        close: "",
        cancel: "",
        minimize: "",
        maximize: "",
        restore: "",
        settings: "",
        info: "",
        download: "",
        play: "",
        stop: "",
        check: "",
        completed: "",
        error: "",
        warning: "",
        video: "",
        audio: "",
        captions: "",
        globe: "",
        characters: "",
        page: "",
        library: "",
        more: "",
        clear: "",
        mic: "",
        openExternal: "",
        sync: "",
        refresh: "",
        chevronDown: "",
        chevronRight: "",
        speaker: "",
        workflow: "",
        arrowUp: "",
        arrowDown: "",
        speed: "",
        menu: "",
        home: "\uE80F",
        pause: "\uE769",
        volume: "\uE767",
        mute: "\uE74F",
        edit: "\uE70F",
        save: "\uE74E",
        person: "\uE77B",
        back: "\uE72B",
        auto: ""
    })

    // ── Selectable icons (bundled Fluent System Icons) ───────────────────────
    // A page tab, a Preferences section, or a toggle that is on shows its icon filled, and outlined
    // otherwise (Icon's `selectable` and `selected`). Segoe Fluent Icons has no filled form for most of
    // them, so both forms come from two small fonts cut from Microsoft's Fluent System Icons (MIT):
    // assets/fonts, made by gfgRoyal Media Downloader's scripts/make_icon_fonts.py, the same files in
    // every gfgRoyal app. Until they load, or if they can't, these icons stay Segoe's.
    readonly property FontLoader _fluentRegular: FontLoader { source: "../../assets/fonts/FluentSystemIcons-Regular.ttf" }
    readonly property FontLoader _fluentFilled: FontLoader { source: "../../assets/fonts/FluentSystemIcons-Filled.ttf" }
    readonly property bool fluentReady: _fluentRegular.status === FontLoader.Ready && _fluentFilled.status === FontLoader.Ready
    readonly property string fluentRegular: _fluentRegular.name
    readonly property string fluentFilled: _fluentFilled.name
    // Their designs keep a margin inside the em that Segoe's fill, so they're drawn this much larger.
    readonly property real fluentScale: 1.25
    // An icon name and its glyphs, outlined and filled.
    readonly property var fluentIcons: ({
        mic: ["\uE7F9", "\uE807"],
        globe: ["\uF45A", "\uF45E"],
        characters: ["\uF4F3", "\uF4FD"],
        speaker: ["\uEB42", "\uEB4B"],
        workflow: ["\uECD9", "\uECD7"],
        captions: ["\uE379", "\uE38E"],
        info: ["\uF4A3", "\uF4AA"],
        settings: ["\uF6A9", "\uF6B2"],
        speed: ["\uED9B", "\uED9B"],
        sync: ["\uF190", "\uF190"],
        auto: ["\uE618", "\uE625"],
        home: ["\uF480", "\uF487"],
        // The rest are drawn from here on Linux only.
        add: ["\uF109", "\uF109"],
        folder: ["\uF418", "\uF41C"],
        folderOpen: ["\uF42E", "\uF432"],
        remove: ["\uEBD0", "\uEBCA"],
        delete: ["\uF34C", "\uF34C"],
        close: ["\uF369", "\uF369"],
        cancel: ["\uF369", "\uF369"],
        minimize: ["\uEBD0", "\uEBCA"],
        maximize: ["\uE7EB", "\uE7F9"],
        restore: ["\uEB96", "\uEB9F"],
        download: ["\uF150", "\uF150"],
        play: ["\uF605", "\uF60F"],
        stop: ["\uF72A", "\uF742"],
        check: ["\uF294", "\uF294"],
        completed: ["\uF298", "\uF298"],
        error: ["\uF3F1", "\uF3F0"],
        warning: ["\uF869", "\uF881"],
        video: ["\uF84C", "\uF864"],
        audio: ["\uE854", "\uE862"],
        page: ["\uF378", "\uF378"],
        library: ["\uE762", "\uE770"],
        more: ["\uE824", "\uE832"],
        clear: ["\uF36D", "\uF36D"],
        openExternal: ["\uF582", "\uF58C"],
        refresh: ["\uF13D", "\uF13D"],
        chevronDown: ["\uF2A3", "\uF2A3"],
        chevronRight: ["\uF2B0", "\uF2B0"],
        arrowUp: ["\uF19B", "\uF19B"],
        arrowDown: ["\uF148", "\uF148"],
        menu: ["\uF560", "\uF56A"],
        pause: ["\uF5A1", "\uF5AB"],
        volume: ["\uEB42", "\uEB4B"],
        mute: ["\uEB4A", "\uEB53"],
        edit: ["\uF3DD", "\uF3DC"],
        save: ["\uF67F", "\uF689"],
        person: ["\uF5BD", "\uF5C7"],
        back: ["\uF15B", "\uF15B"]
    })
}
