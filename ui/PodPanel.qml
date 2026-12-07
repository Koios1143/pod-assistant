import QtQuick
import Quickshell
import Quickshell.Wayland

// A floating rectangle beside the dialog box for content that does not suit it (design.md §4.8):
// the full log of this summon for now; documents, the bunker preview and plugin views later.
// A layer window, so Hyprland never tiles it; mapping it takes the keyboard (OnDemand), so Esc and
// Ctrl+C work at once. Drag the title bar to move it, the corner to resize it. Not full screen.
PanelWindow {
    id: root

    property string title: ""
    property string body: ""             // rich text; the owner escapes anything untrusted
    property bool followEnd: true        // keep the last line in view as body grows
    property real presence: 1            // the owner's translucency while the user works elsewhere
    readonly property bool focused: frame.Window.active
    signal dismissed()

    // Position and size in screen px, kept for this summon only like the Pod's spots (§4.7).
    property real px: -1
    property real py: -1
    property real pw: Math.round(screen.width * 0.45)
    property real ph: Math.round(screen.height * 0.55)
    function place() {
        if (px < 0) { px = Math.round((screen.width - pw) / 2); py = Math.round(screen.height * 0.08); }
        px = Math.max(0, Math.min(px, screen.width - pw));
        py = Math.max(0, Math.min(py, screen.height - ph));
    }
    function reset() { px = -1; py = -1; pw = Math.round(screen.width * 0.45); ph = Math.round(screen.height * 0.55); }
    onVisibleChanged: if (visible) place()

    color: "transparent"
    anchors { top: true; left: true }
    margins { left: px; top: py }
    implicitWidth: pw
    implicitHeight: ph
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand
    WlrLayershell.namespace: "pod-assistant-panel"

    Rectangle {
        id: frame
        anchors.fill: parent
        opacity: root.presence
        Behavior on opacity { NumberAnimation { duration: 150 } }
        color: Theme.bg
        border.color: Theme.frameSoft; border.width: 1
        focus: true
        Keys.onEscapePressed: root.dismissed()

        // Title bar: drag to move.
        Rectangle {
            id: bar
            width: parent.width; height: 38
            color: Theme.bg2
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.rail }
            Text {
                anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
                text: root.title; color: Theme.accent
                font.family: Theme.face; font.pixelSize: 16
            }
            Text {
                id: close
                anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                text: "✕"; color: closeArea.containsMouse ? Theme.selInk : Theme.muted
                font.pixelSize: 16
                MouseArea { id: closeArea; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; onClicked: root.dismissed() }
            }
            MouseArea {
                anchors { fill: parent; rightMargin: 40 }
                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                property point start
                property point origin
                onPressed: mouse => { start = mapToGlobal(mouse.x, mouse.y); origin = Qt.point(root.px, root.py); }
                onPositionChanged: mouse => {
                    const p = mapToGlobal(mouse.x, mouse.y);
                    root.px = origin.x + p.x - start.x; root.py = origin.y + p.y - start.y;
                    root.place();
                }
            }
        }

        Flickable {
            id: flick
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
            contentWidth: width; contentHeight: text.contentHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            onContentHeightChanged: if (root.followEnd) contentY = Math.max(0, contentHeight - height)

            TextEdit {
                id: text
                width: flick.width
                readOnly: true
                selectByMouse: true
                persistentSelection: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.RichText
                color: Theme.ink; selectionColor: Theme.accent; selectedTextColor: Theme.bg
                font.family: Theme.face; font.pixelSize: 17
                text: root.body
                Keys.onEscapePressed: root.dismissed()
            }
        }

        // Bottom-right grip: drag to resize.
        Text {
            anchors { right: parent.right; bottom: parent.bottom; margins: 3 }
            text: "◢"; color: Theme.rail; font.pixelSize: 14
            MouseArea {
                anchors.fill: parent; anchors.margins: -6
                cursorShape: Qt.SizeFDiagCursor
                property point start
                property size origin
                onPressed: mouse => { start = mapToGlobal(mouse.x, mouse.y); origin = Qt.size(root.pw, root.ph); }
                onPositionChanged: mouse => {
                    const p = mapToGlobal(mouse.x, mouse.y);
                    root.pw = Math.max(360, Math.min(root.screen.width - root.px, origin.width + p.x - start.x));
                    root.ph = Math.max(220, Math.min(root.screen.height - root.py, origin.height + p.y - start.y));
                }
            }
        }
    }
}
