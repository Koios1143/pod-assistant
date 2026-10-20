pragma Singleton
import QtQuick

// Palette from ~/.config/quickshell/nier-launcher (dark NieR); faces and box colour chosen by the user (2026-10-20).
QtObject {
    readonly property string face: "IBM Plex Sans TC"
    readonly property string mono: "IBM Plex Mono"
    readonly property color bg: "#171817"
    readonly property color bg2: "#171817"
    readonly property color sel: "#2d2920"
    readonly property color ink: "#d7d0c4"
    readonly property color selInk: "#ece6da"
    readonly property color muted: "#8a8377"
    readonly property color rail: "#5b5649"
    readonly property color accent: "#d99b45"
    readonly property color alert: "#c8553d"
    readonly property color frameSoft: Qt.rgba(91 / 255, 86 / 255, 73 / 255, 0.55)
}
