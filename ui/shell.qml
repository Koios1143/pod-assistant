// Pod UI. Run from the repo root:  qs -p ui
//   qs -p ui ipc call pod summon | dismiss
import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Io

Scope {
    id: root

    // phase: input (waiting for a query), busy (query sent), typing, wait (segment shown, Enter next),
    // options (choose one)
    property string phase: "input"
    property string podState: "idle"
    property string turn: ""
    property var segments: []
    property var options: []
    property int segIndex: 0
    property int shown: 0
    property int optionIndex: 0
    property bool summoned: false
    property bool leaving: false            // dismissed, the Pod still playing its exit

    // The daemon sends `idle` right after a turn's last `say`, which would cut a report or alert clip
    // short before the line is even typed. The Pod keeps its clip until the user has read the turn.
    readonly property bool reading: phase === "typing" || phase === "wait" || phase === "options"
    property string animState: "idle"
    onReadingChanged: if (!reading) animState = podState
    function setPodState(pod) {
        podState = pod;
        if (pod !== "idle" || !reading) animState = pod;
    }

    readonly property var current: segments[segIndex]
    readonly property var tagNames: ({ report: "報告", proposal: "提案", alert: "警告", query: "詢問" })
    readonly property string statusLine: client.up ? "" : "警告：無法連線到 daemon。請先在終端機執行 uv run --project ~/pod-assistant/daemon pod-dev serve"
    readonly property bool lineDone: current !== undefined && shown >= current.text.length

    // Hook for per-character sound. Intentionally empty: the original game SFX are copyrighted
    // and must not be committed. Drop a SoundEffect (QtMultimedia) in here, pointing at a file
    // under private_data/.
    function playTypeSound(ch) {}

    function summon() {
        const name = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : "";
        const match = Quickshell.screens.find(s => s.name === name);
        if (match) win.screen = match;
        if (!summoned) pod.enter();
        summoned = true;
        leaving = false;
        startInput();
    }
    function dismiss() {
        if (!summoned) return;
        client.dismiss();
        summoned = false;
        leaving = true;
        pod.leave();
    }

    function startInput() {
        phase = "input";
        segments = []; options = [];
        box.clearInput();
        focusTimer.restart();
    }
    function onSay(t, segs, opts) {
        turn = t; segments = segs; options = opts; optionIndex = 0;
        segIndex = 0; shown = 0; phase = "typing";
        typer.restart();
    }
    // The last segment of a proposal shows its options as soon as it is fully typed: the question
    // stays on screen, so an extra Enter before the options would be redundant.
    function segmentDone() {
        typer.stop();
        if (segIndex + 1 === segments.length && options.length > 0) {
            client.ack(turn, segIndex);
            phase = "options";
        } else {
            phase = "wait";
        }
    }
    function advance() {
        if (phase === "typing") { shown = current.text.length; return; }
        if (phase !== "wait") return;
        client.ack(turn, segIndex);
        if (segIndex + 1 < segments.length) { segIndex++; shown = 0; phase = "typing"; typer.restart(); }
        else startInput();
    }
    function choose() {
        const id = options[optionIndex].id;
        if (id === "run") pod.confirm();
        client.choose(turn, id);
        options = []; phase = "busy";
    }
    function submit(text) {
        client.query(text);
        box.clearInput();
        phase = "busy";
    }

    Timer {
        id: typer
        interval: 32; repeat: true
        onTriggered: {
            if (root.phase !== "typing") { stop(); return; }
            if (root.shown < root.current.text.length) {
                root.playTypeSound(root.current.text[root.shown]);
                root.shown++;
            }
            if (root.shown >= root.current.text.length) root.segmentDone();
        }
    }
    onShownChanged: if (phase === "typing" && lineDone) segmentDone()

    Timer { id: focusTimer; interval: 60; onTriggered: box.focusInput() }

    PodClient {
        id: client
        onSay: (t, segs, opts) => root.onSay(t, segs, opts)
        onPodState: pod => root.setPodState(pod)
        onDaemonError: msg => root.onSay(root.turn, [{ tag: "alert", text: msg }], [])
        onUpChanged: root.setPodState(up ? "idle" : "alert")
    }

    IpcHandler {
        target: "pod"
        function summon(): void { root.summon(); }
        function dismiss(): void { root.dismiss(); }
        // Dev only: show an animation state until the daemon sends the next one.
        function debugState(state: string): void { root.setPodState(state); }
    }

    // Click-outside dismiss: while Pod is up, a transparent full-screen backdrop sits one layer
    // below it (Top, under the Pod's Overlay) and any click on it dismisses Pod. The Pod window's
    // input region is only the box and the Pod, so clicks elsewhere fall through to the backdrop.
    // (A HyprlandFocusGrab on the layer surface never reported the outside click.)
    PanelWindow {
        visible: root.summoned
        screen: win.screen
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        WlrLayershell.namespace: "pod-assistant-backdrop"
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onPressed: root.dismiss()
        }
    }

    // The window stays mapped while dismissed (transparent, no input, no keyboard focus).
    // Hiding it would recreate the QQuickWindow on the next summon, and QtQuick3D's View3D
    // segfaults when it is moved to a new window (QQuick3DSceneManager::setWindow).
    PanelWindow {
        id: win
        color: "transparent"
        anchors { bottom: true; left: true; right: true }
        implicitHeight: 640
        exclusiveZone: 0
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.summoned ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        WlrLayershell.namespace: "pod-assistant"
        // Only the dialog box and the Pod take input; a click anywhere else reaches the backdrop.
        mask: Region {
            item: root.summoned ? box : nothing
            Region { item: root.summoned ? pod : nothing }
        }

        Item { id: nothing; width: 0; height: 0 }

        Item {
            id: stage
            visible: root.summoned || root.leaving
            width: Math.min(1100, parent.width - 80); height: parent.height - 40
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 40 }
            focus: true

            Keys.onEscapePressed: root.dismiss()
            Keys.onPressed: event => {
                if (root.phase === "input") return;
                const k = event.key;
                if (k === Qt.Key_Return || k === Qt.Key_Enter) {
                    if (root.phase === "options") root.choose(); else root.advance();
                    event.accepted = true;
                } else if (root.phase === "options" && k === Qt.Key_Up) {
                    root.optionIndex = Math.max(0, root.optionIndex - 1); event.accepted = true;
                } else if (root.phase === "options" && k === Qt.Key_Down) {
                    root.optionIndex = Math.min(root.options.length - 1, root.optionIndex + 1); event.accepted = true;
                }
            }

            PodView {
                id: pod
                anchors { left: parent.left; bottom: box.top }
                width: 300; height: 260
                podState: root.animState
                onGone: root.leaving = false
            }

            DialogBox {
                id: box
                visible: root.summoned
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: Math.max(180, contentHeight)
                inputMode: root.phase === "input" && root.statusLine === ""
                busy: root.phase === "busy"
                statusLine: root.statusLine
                prefix: root.current ? root.tagNames[root.current.tag] : ""
                shownText: root.current ? root.current.text.substring(0, root.shown) : ""
                lineDone: root.lineDone
                options: root.phase === "options" ? root.options : []
                optionIndex: root.optionIndex
                onSubmitted: text => root.submit(text)
                onEscaped: root.dismiss()
            }
        }
    }
}
