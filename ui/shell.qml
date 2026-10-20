// Pod UI. Run from the repo root:  qs -p ui
//   qs -p ui ipc call pod summon | dock | dismiss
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

    // The UI state machine (design.md §4.7).
    //   active   the dialog box is shown and has the keyboard
    //   docked   the Pod waits in the top-right corner; box hidden, conversation kept, keyboard released
    //   leaving  Esc: the exit clip is playing, then hidden
    //   hidden   nothing on screen; the daemon has dropped the conversation
    property string mode: "hidden"
    readonly property var transitions: ({
        summon:  { hidden: "active", leaving: "active", docked: "active" },
        dock:    { active: "docked" },
        dismiss: { active: "leaving", docked: "leaving" },
        gone:    { leaving: "hidden" }
    })
    function send(event) {
        const next = transitions[event][mode];
        if (next === undefined) return;
        const prev = mode;
        mode = next;
        switch (next) {
        case "active":
            if (prev === "docked") resume(); else start();
            fly.to = 0; fly.restart();
            break;
        case "docked":
            Hyprland.refreshMonitors();
            fly.to = 1; fly.restart();
            break;
        case "leaving":
            client.dismiss();
            pod.leave();
            break;
        case "hidden":
            fly.stop(); flight = 0;
            break;
        }
    }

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

    function start() {
        const name = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : "";
        const match = Quickshell.screens.find(s => s.name === name);
        if (match) win.screen = match;
        pod.enter();
        startInput();
    }
    // The daemon kept its task state, so the box comes back exactly as it was left. A `say` that
    // arrived while docked starts typing now.
    function resume() {
        if (phase === "typing") typer.restart();
        focusTimer.restart();
    }

    // 0 at the rest spot above the box, 1 in the corner.
    property real flight: 0
    NumberAnimation { id: fly; target: root; property: "flight"; duration: 650; easing.type: Easing.InOutCubic }

    function startInput() {
        phase = "input";
        segments = []; options = [];
        box.clearInput();
        focusTimer.restart();
    }
    function onSay(t, segs, opts) {
        turn = t; segments = segs; options = opts; optionIndex = 0;
        segIndex = 0; shown = 0; phase = "typing";
        if (mode === "active") typer.restart();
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

    Timer {
        id: focusTimer
        interval: 60
        onTriggered: if (root.phase === "input") box.focusInput(); else stage.forceActiveFocus()
    }

    PodClient {
        id: client
        onSay: (t, segs, opts) => root.onSay(t, segs, opts)
        onPodState: pod => root.setPodState(pod)
        onDaemonError: msg => root.onSay(root.turn, [{ tag: "alert", text: msg }], [])
        onUpChanged: root.setPodState(up ? "idle" : "alert")
    }

    IpcHandler {
        target: "pod"
        function summon(): void { root.send("summon"); }
        function dock(): void { root.send("dock"); }
        function dismiss(): void { root.send("dismiss"); }
        function uiState(): string { return root.mode; }
        // Dev only: show an animation state until the daemon sends the next one.
        function debugState(state: string): void { root.setPodState(state); }
    }

    // The window stays mapped while hidden (transparent, no input, no keyboard focus).
    // Hiding it would recreate the QQuickWindow on the next summon, and QtQuick3D's View3D
    // segfaults when it is moved to a new window (QQuick3DSceneManager::setWindow).
    PanelWindow {
        id: win
        color: "transparent"
        // Full screen, so a click anywhere outside the box and the Pod reaches this window and
        // docks Pod (a separate backdrop layer or a HyprlandFocusGrab never saw those clicks).
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.mode === "active" ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        WlrLayershell.namespace: "pod-assistant"
        // Docked, only the Pod takes input, so the rest of the screen works normally.
        mask: Region { item: root.mode === "active" ? outside : root.mode === "docked" ? podHit : nothing }

        // Below the bars' reserved strip (nierbar), so the docked Pod does not sit on them.
        readonly property int topInset: Hyprland.monitorFor(screen)?.lastIpcObject?.reserved?.[1] ?? 0

        Item { id: nothing; width: 0; height: 0 }

        MouseArea {
            id: outside
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            cursorShape: root.mode === "docked" ? Qt.PointingHandCursor : Qt.ArrowCursor
            onPressed: mouse => {
                if (root.mode === "docked") { root.send("summon"); return; }
                const inside = item => item.visible && item.contains(mapToItem(item, mouse.x, mouse.y));
                if (inside(box) || inside(podHit)) { mouse.accepted = false; return; }
                root.send("dock");
            }
        }

        Item {
            id: stage
            visible: root.mode !== "hidden"
            width: Math.min(1100, parent.width - 80); height: parent.height - 40
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 40 }
            focus: true

            Keys.onEscapePressed: root.send("dismiss")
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

            DialogBox {
                id: box
                opacity: root.mode === "active" ? 1 : 0
                visible: opacity > 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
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
                onEscaped: root.send("dismiss")
            }
        }

        // The Pod lives outside the stage so it can fly between the rest spot (left, above the box)
        // and the corner, shrinking to dockScale on the way. The view is larger than the Pod itself;
        // podHit is the Pod's body (bodyW × bodyH around the view's centre, idle sway included), scaled.
        PodView {
            id: pod
            readonly property real dockScale: 0.6
            readonly property real margin: 16
            readonly property real bodyW: 170
            readonly property real bodyH: 210
            readonly property point rest: Qt.point(stage.x, stage.y + stage.height - box.height - height)
            readonly property point corner: Qt.point(
                win.width - margin - bodyW * dockScale / 2 - width / 2,
                win.topInset + margin + bodyH * dockScale / 2 - height / 2)
            visible: root.mode !== "hidden"
            width: 300; height: 260
            x: rest.x + (corner.x - rest.x) * root.flight
            y: rest.y + (corner.y - rest.y) * root.flight
            scale: 1 - (1 - dockScale) * root.flight
            podState: root.animState
            onGone: root.send("gone")
        }
        Item {
            id: podHit
            width: pod.bodyW * pod.scale; height: pod.bodyH * pod.scale
            x: pod.x + (pod.width - width) / 2
            y: pod.y + (pod.height - height) / 2
        }
    }
}
