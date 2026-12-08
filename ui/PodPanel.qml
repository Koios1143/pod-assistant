import QtQuick
import Quickshell
import Quickshell.Wayland

// A floating rectangle beside the dialog box for content that does not suit it (design.md §4.8):
// the full log of this summon, the bunker preview (editable), and documents and plugin views later.
// A layer window, so Hyprland never tiles it; mapping it takes the keyboard (OnDemand), so Esc and
// Ctrl+C work at once. Drag the title bar to move it, the corner to resize it. Not full screen.
PanelWindow {
    id: root

    property string title: ""
    property string body: ""             // rich text; the owner escapes anything untrusted
    // Editable: plain text the user may change, loaded once with edit(); 送出 hands back what is there.
    property bool editable: false
    property string submitLabel: "送出"
    // The caret starts at the end, below the # notes, so what the user types is sent.
    function edit(text) { editor.text = text; editor.cursorPosition = editor.length; }
    readonly property alias editedText: editor.text
    signal submitted(string text)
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
        Keys.onPressed: event => {
            if (root.editable && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
                root.submitted(editor.text); event.accepted = true;
            }
        }

        // Title bar: drag to move.
        Rectangle {
            id: bar
            width: parent.width; height: 38
            color: Theme.bg2
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.rail }
            // Same header as the dialog box (#222): a thin accent line on top, a small square and the spaced title
            Rectangle { width: parent.width; height: 2; color: Theme.accent; opacity: 0.7 }
            Row {
                anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
                spacing: 10
                Rectangle { width: 10; height: 10; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Text { text: root.title; color: Theme.accent; font.family: Theme.face; font.pixelSize: 15; font.letterSpacing: 2 }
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
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: footer.top; margins: 16 }
            contentWidth: width; contentHeight: root.editable ? editor.contentHeight + 8 : text.contentHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            onContentHeightChanged: if (root.followEnd) contentY = Math.max(0, contentHeight - height)

            TextEdit {
                id: text
                visible: !root.editable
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
            TextEdit {
                id: editor
                visible: root.editable
                focus: root.editable
                width: flick.width
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                color: Theme.ink; selectionColor: Theme.accent; selectedTextColor: Theme.bg
                font.family: Theme.mono; font.pixelSize: 15
                Keys.onEscapePressed: root.dismissed()
                Keys.onPressed: event => {
                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
                        root.submitted(editor.text); event.accepted = true;
                    }
                }
                // Keep the caret in view while typing.
                onCursorRectangleChanged: {
                    if (cursorRectangle.y < flick.contentY) flick.contentY = cursorRectangle.y;
                    else if (cursorRectangle.y + cursorRectangle.height > flick.contentY + flick.height)
                        flick.contentY = cursorRectangle.y + cursorRectangle.height - flick.height;
                }
            }
        }

        // Editable only: 送出 (Ctrl+Enter) and 取消 (Esc).
        Item {
            id: footer
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: root.editable ? 48 : 0
            visible: root.editable
            Rectangle { width: parent.width; height: 1; color: Theme.rail }
            Row {
                anchors { right: parent.right; rightMargin: 28; verticalCenter: parent.verticalCenter }
                spacing: 18
                Repeater {
                    model: [{ id: "submit", label: root.submitLabel + "（Ctrl+Enter）" }, { id: "cancel", label: "取消（Esc）" }]
                    delegate: Text {
                        required property var modelData
                        text: "▸ " + modelData.label
                        color: area.containsMouse ? Theme.selInk : modelData.id === "submit" ? Theme.accent : Theme.muted
                        font.family: Theme.face; font.pixelSize: 16
                        MouseArea {
                            id: area; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true
                            onClicked: if (parent.modelData.id === "submit") root.submitted(editor.text); else root.dismissed()
                        }
                    }
                }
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
