// Pod UI. Run from the repo root:  qs -p ui
//   qs -p ui ipc call pod summon | dock | toggle | dismiss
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
    //   away     the user focused another window: box and Pod stay on top, translucent, and keep
    //            typing; summon or a click on them brings the keyboard back (pillar 6, proposals.md P2)
    //   docked   the Pod waits in a corner (bottom-right by default); box hidden, conversation kept,
    //            keyboard released
    //   leaving  Esc: the exit clip is playing, then hidden
    //   hidden   nothing on screen; the daemon has dropped the conversation
    property string mode: "hidden"
    readonly property var transitions: ({
        summon:  { hidden: "active", leaving: "active", docked: "active", away: "active" },
        blur:    { active: "away" },
        focus:   { away: "active" },
        dock:    { active: "docked", away: "docked" },
        dismiss: { active: "leaving", docked: "leaving", away: "leaving" },
        gone:    { leaving: "hidden" }
    })
    function send(event) {
        const next = transitions[event][mode];
        if (next === undefined) return;
        const prev = mode;
        drag("cancel");
        mode = next;
        switch (next) {
        case "active":
            if (event === "summon") snapshot();  // a click back from away keeps the summon's context
            if (prev === "docked" || prev === "away") resume(); else { spots.reset(); start(); }  // after Esc: default spots
            fly.to = 0; fly.restart();
            if (prev === "away" && event === "summon") takeKeyboard();
            break;
        case "docked":
            Hyprland.refreshMonitors();
            fly.to = 1; fly.restart();
            break;
        case "leaving":
            log = []; logOpen = false; logPanel.reset(); docOpen = false; docPanel.reset(); draftId = ""; draftPanel.reset(); chart = null; chartPanel.reset();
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
        // A choice like 了解 ends the turn with `idle` and no `say` (protocol.md allows either);
        // without this the dialog would sit on 「…」 and ignore Enter.
        if (pod === "idle" && phase === "busy") startInput();
    }

    readonly property var current: segments[segIndex]
    readonly property var tagNames: ({ report: "報告", proposal: "提案", alert: "警告", query: "詢問" })
    readonly property var sourceNames: ({ model: "本地模型・未經確認", bunker: "地堡・未經確認" })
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

    // What the docked Pod shows beside it: still working, or an answer waiting to be read (2026-12-08 user:
    // 「需要有一個看得出來的狀態是現在 pod 已經處理好訊息了」). Empty while active or with nothing pending.
    readonly property string readyNote: {
        if (mode !== "docked") return "";
        if (phase === "busy") return "處理中";
        if (phase === "options") return "等你選擇";
        if (phase === "typing" || phase === "wait")
            return segments.some(s => s.tag === "alert") ? "警告待讀" : "報告就緒";
        return "";
    }

    // 0 at the active spot, 1 at the docked spot.
    property real flight: 0
    NumberAnimation { id: fly; target: root; property: "flight"; duration: 650; easing.type: Easing.InOutCubic }

    function startInput() {
        phase = "input";
        segments = []; options = [];
        box.clearInput();
        focusTimer.restart();
    }
    // The box shows at most this many lines of a segment; the full text is in the log panel (Ctrl+H,
    // design.md §4.8). Without the cap a 15-line status report pushed the box off the bottom of the screen.
    readonly property int boxLines: 8
    function fitBox(seg) {
        const lines = seg.text.split("\n");
        if (lines.length <= boxLines) return seg;
        const rest = lines.length - (boxLines - 1);
        return Object.assign({}, seg, { text: lines.slice(0, boxLines - 1).join("\n") + "\n…（還有 " + rest + " 行，Ctrl+H 看完整的）" });
    }
    function onSay(t, segs, opts) {
        logAdd({ who: "pod", segments: segs });
        segs = segs.map(fitBox);
        turn = t; segments = segs; options = opts; optionIndex = 0;
        segIndex = 0; shown = 0; phase = "typing";
        if (mode === "active" || mode === "away") typer.restart();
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
        else { chart = null; startInput(); }  // read to the end: the card has been seen (#314); Ctrl+H can open it again
    }
    function choose() {
        const id = options[optionIndex].id;
        logAdd({ who: "choice", text: options[optionIndex].label });
        if (draftId !== "") draftId = "";  // 取消 in the box while the bunker draft is open: the daemon cancels it
        if (id === "run" || id === "confirm") pod.confirm();
        if (id === "ok") chart = null;  // 了解: the card has been seen (#314); Ctrl+H can open it again
        client.choose(turn, id);
        options = []; phase = "busy";
    }
    // The desktop context at summon time (design.md §5): the window, selection and clipboard the user
    // was looking at. Taken on every switch to active, docked → active too, since the user may have
    // selected something else meanwhile. The layer-shell window does not change Hyprland's active window,
    // so the snapshot still sees the app underneath. Without pod-summon on PATH it stays empty.
    property var summonContext: ({})
    function snapshot() {
        summonContext = {};
        summoner.running = false;
        summoner.running = true;
    }
    Process {
        id: summoner
        command: [Quickshell.env("POD_SUMMON") || "pod-summon"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.summonContext = JSON.parse(text) || {}; } catch (e) { root.summonContext = {}; }
            }
        }
    }
    function submit(text) {
        chart = null;  // a chart belongs to the answer it came with
        logAdd({ who: "user", text: text });
        client.query(text, summonContext);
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
                // Command output (several lines) types four characters a tick: one at a time took ~8 s for a status report.
                root.shown = root.skipFormulas(Math.min(root.current.text.length, root.shown + (root.current.text.indexOf("\n") >= 0 ? 4 : 1)));
            }
            if (root.shown >= root.current.text.length) root.segmentDone();
        }
    }
    onShownChanged: if (phase === "typing" && lineDone) segmentDone()
    // A formula appears whole (#289): typing into it would show raw TeX ("$ D_{\\text{KL}}(P \\parallel") until its last
    // character, then swap to the picture. When the next stop falls inside a rendered formula, jump to its end.
    function skipFormulas(next) {
        const math = current && current.math ? current.math : {};
        const text = current ? current.text : "";
        for (const k of Object.keys(math)) {
            for (let i = text.indexOf(k); i >= 0; i = text.indexOf(k, i + 1))
                if (i < next && next < i + k.length) next = i + k.length;
        }
        return next;
    }

    Timer {
        id: focusTimer
        interval: 60
        onTriggered: if (root.phase === "input") box.focusInput(); else stage.forceActiveFocus()
    }

    // Keyboard: the box has its own OnDemand layer window, so a click on another window takes the
    // keyboard away, which Qt reports as the box window losing focus (→ away), and a click on the box
    // gives it back. Hyprland only hands an OnDemand layer the keyboard when it maps (2026-12-07:
    // switching Exclusive → OnDemand on a mapped window drops focus), so a summon maps it again.
    property bool remapping: false
    readonly property bool focused: stage.Window.active || podSink.Window.active || chartPanel.focused || logPanel.focused || draftPanel.focused || docPanel.focused
    // Opening or closing the log moves the keyboard between our own windows; the box loses it a moment
    // before the panel gets it, so blur waits.
    //
    // The pointer on the Pod or on one of its cards counts as being with Pod (#313, user: 「當滑鼠在 pod 3D model、
    // pod 叫出的畫面上的時候並不會被認為是 focus 在 pod 系統上」). Hyprland's focus follows the mouse (follow_mouse = 1):
    // a layer that takes no keys never gets the keyboard on hover, and on the way to it the pointer crosses the gap
    // above the box, over the window below, which does. So while Pod is up its window and the cards take the keyboard
    // on hover too (OnDemand) and pass every key to the box (KeySink → strayKey / strayText); blur waits a little,
    // so a quick pass over the gap does not flash the box translucent.
    onFocusedChanged: {
        if (focused) { blurTimer.stop(); send("focus"); }
        else if (!remapping) blurTimer.restart();
    }
    Timer {
        id: blurTimer
        interval: 250
        onTriggered: if (!root.focused && !root.remapping) root.send("blur")
    }
    // The box's keys, wherever they were typed.
    function boxKey(event) {
        const k = event.key, ctrl = (event.modifiers & Qt.ControlModifier) !== 0;
        if (k === Qt.Key_Escape) { send("dismiss"); event.accepted = true; return; }
        if (ctrl && k === Qt.Key_H) { toggleLog(); event.accepted = true; return; }
        if (ctrl && k === Qt.Key_D) { send("dock"); event.accepted = true; return; }
        if (phase === "input") return;
        if (k === Qt.Key_Return || k === Qt.Key_Enter) {
            if (phase === "options") choose(); else advance();
            event.accepted = true;
        } else if (phase === "options" && (k === Qt.Key_Up || k === Qt.Key_Left)) {
            optionIndex = Math.max(0, optionIndex - 1); event.accepted = true;
        } else if (phase === "options" && (k === Qt.Key_Down || k === Qt.Key_Right || k === Qt.Key_Tab)) {
            optionIndex = Math.min(options.length - 1, optionIndex + 1); event.accepted = true;
        }
    }
    // A key that reached the Pod's window or a card: the box's keys, and while asking, typing goes into the box.
    function strayKey(event) {
        boxKey(event);
        if (event.accepted || phase !== "input") { event.accepted = true; return; }
        const k = event.key;
        if (k === Qt.Key_Return || k === Qt.Key_Enter) { box.submitInput(); event.accepted = true; }
        else if (k === Qt.Key_Backspace) { box.backspace(); event.accepted = true; }
        // other keys: text arrives through the sink's own input (strayText), committed input-method text included
    }
    function strayText(t) {
        box.strayPreedit = "";
        if (phase === "input" && (mode === "active" || mode === "away")) box.insertText(t); }
    function takeKeyboard() {
        remapping = true;
        Qt.callLater(() => { remapping = false; focusTimer.restart(); });
    }
    // The full log of this summon (pillar 8, proposals.md P4): what the UI sent and was told, kept in
    // memory and dropped on Esc like the daemon's conversation (§4.7). Ctrl+H or `ipc call pod log`.
    property var log: []
    property bool logOpen: false
    function logAdd(entry) { log = log.concat([entry]); }
    function toggleLog() {
        if (mode !== "active" && mode !== "away") return;
        logOpen = !logOpen;
        if (!logOpen) takeKeyboard();
    }
    function esc(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
                .replace(/ {2,}/g, m => "&nbsp;".repeat(m.length)).replace(/\n/g, "<br>");
    }
    // Formulas in the log, as in the dialog box (DialogBox.withMath): the rendered picture in place of the TeX source.
    // heights (Segment.math_h) and scale: the log's text is 16 px, the box's 20 px, so its formulas are drawn at 0.8 (#305)
    function withMath(text, math, render, heights, scale) {
        const keys = Object.keys(math || {}).filter(k => text.indexOf(k) >= 0);
        keys.forEach((k, i) => { text = text.split(k).join("\u0001" + i + "\u0002"); });
        let html = render(text);
        keys.forEach((k, i) => {
            const h = heights && heights[k] && scale ? ' height="' + Math.round(heights[k] * scale) + '"' : "";
            const img = '<img src="file://' + math[k] + '"' + h + ' style="vertical-align: middle">';
            html = html.split("\u0001" + i + "\u0002").join(k.startsWith("$$") || k.startsWith("\\[") ? "<br>" + img + "<br>" : img);
        });
        return html;
    }
    readonly property string logText: {
        if (log.length === 0) return '<p><font color="' + Theme.muted + '">這次叫出 Pod 之後還沒有對話。</font></p>';
        // Same language as the dialog box (#222, docs/ui-rubric.md): each turn starts with what the user said, set apart by a rule;
        // Pod's segments sit under it, indented, with the prefix as a small spaced label like the box's header line.
        const label = (t, c) => '<span style="font-size:13px; letter-spacing:3px; color:' + c + '">' + t + "</span>";
        const rows = [];
        let first = true;
        for (const e of log) {
            if (e.who === "user") {
                if (!first) rows.push('<hr style="background-color:' + Theme.rail + '; height:1px; border:none">');
                rows.push('<p style="margin-top:6px; margin-bottom:8px">' + label("你", Theme.muted) + "&nbsp;&nbsp;"
                    + '<span style="color:' + Theme.selInk + '; font-size:18px">' + esc(e.text) + "</span></p>");
            } else if (e.who === "panel") {
                // The card that came with this answer: closed once read (#314), opened again from here
                rows.push('<p style="margin-left:18px; margin-bottom:6px"><a href="panel:' + log.indexOf(e) + '" style="color:' + Theme.accent
                    + '; text-decoration:none">' + label("▸ 再看一次：" + esc(e.title), Theme.accent) + "</a></p>");
            } else if (e.who === "choice") {
                rows.push('<p style="margin-left:18px; margin-bottom:6px">' + label("▸ " + esc(e.text), Theme.muted) + "</p>");
            } else for (const g of e.segments) {
                const c = g.tag === "alert" ? Theme.alert : Theme.accent;
                const note = sourceNames[g.source] || g.note;
                const table = /\n {2,}/.test(g.text);
                const body = withMath(g.text, g.math, t => table ? '<span style="font-family:' + Theme.mono + '; font-size:15px">' + esc(t) + "</span>" : esc(t), g.math_h, 0.8);
                // The label stays on the text's line (one line per short segment); a note from the model goes after the text
                rows.push('<p style="margin-left:18px; margin-bottom:6px">' + label(tagNames[g.tag] || g.tag, c) + "&nbsp;&nbsp;" + body
                    + (note ? "&nbsp;&nbsp;" + label(esc(note), Theme.muted) : "") + "</p>");
            }
            first = false;
        }
        return rows.join("");
    }

    // A long read-only text (a long ▸ 解說, design.md §4.8): scrollable, selectable, Esc closes.
    property string docTitle: ""
    property string docBody: ""
    property bool docOpen: false
    function openDocument(title, content, math) {
        docTitle = title; docBody = documentHtml(content, math || ({})); docOpen = true;
    }
    // Paragraphs of a long ▸ 解說 (#230): a command (「完整指令：…」) and indented blocks in the mono face, so a shell script reads as one;
    // the label before the command muted like the box's header line.
    function documentHtml(content, math) {
        return content.split("\n\n").map(p => {
            const m = p.match(/^(完整指令|指令)：([\s\S]*)$/);
            if (m) return '<p><span style="font-size:13px; letter-spacing:2px; color:' + Theme.accent + '">' + m[1] + '</span><br>'
                + '<span style="font-family:' + Theme.mono + '; font-size:14px; color:' + Theme.selInk + '">' + esc(m[2]) + "</span></p>";
            if (/\n {2,}/.test(p)) return '<p><span style="font-family:' + Theme.mono + '; font-size:14px">' + esc(p) + "</span></p>";
            return "<p>" + withMath(p, math, esc) + "</p>";
        }).join("");
    }
    function closeDocument() { docOpen = false; takeKeyboard(); }

    // A chart (panel kind chart, protocol.Chart): a card above the box while its answer is read; the box keeps
    // the keyboard. The next question or Esc closes it.
    property var chart: null
    property string chartKind: "chart"
    function panelTitle(f) {
        return f.kind === "image" || f.kind === "video" ? (f.caption || "圖片") : f.kind === "weather" ? f.place + "　天氣" : f.kind === "visual" ? f.block.title : f.title;
    }
    function openChart(content, again) {
        let next = null;
        try { next = JSON.parse(content); } catch (e) { next = null; }
        if (next && !again) logAdd({ who: "panel", content: content, title: panelTitle(next) });
        // A picture and a chart want different card sizes: switching kinds starts from the default size again.
        const kindOf = f => f.kind === "image" || f.kind === "video" ? "image" : f.kind === "weather" || f.kind === "visual" ? f.kind : "chart";
        if (next && chartKind !== kindOf(next)) { chartKind = kindOf(next); chartPanel.tall = chartKind === "image" ? 400 : chartKind === "weather" ? 330 : chartKind === "visual" ? 460 : 320; chartPanel.reset(); }
        chart = next;
    }

    // The bunker preview (design.md §4.10): what would be sent, editable, in a floating panel. Nothing
    // leaves the machine until 送出 there; the daemon cancels on 取消 in either place.
    property string draftId: ""
    property string draftTitle: ""
    function openDraft(id, title, content) {
        draftTitle = title; draftId = id;
        draftPanel.edit(content);
    }
    function submitDraft(text) {
        const id = draftId;
        draftId = "";
        options = []; phase = "busy";
        logAdd({ who: "choice", text: "送出到地堡" });
        client.panelSubmit(id, text);
        takeKeyboard();
    }
    function cancelDraft() {
        const id = draftId;
        draftId = "";
        options = []; phase = "busy";
        logAdd({ who: "choice", text: "取消（沒有送出）" });
        client.panelCancel(id);
        takeKeyboard();
    }

    // Plugins that reach the network or record (pillar 3): the daemon turns these on and off around the
    // tool run. The UI draws them, so a plugin cannot hide its own indicator.
    property var indicators: ({})

    // 1 normally, translucent while away: still readable, clearly not waiting for keys.
    readonly property real presence: mode === "away" ? 0.6 : 1

    PodClient {
        id: client
        onSay: (t, segs, opts) => root.onSay(t, segs, opts)
        onPodState: pod => root.setPodState(pod)
        onDaemonError: msg => root.onSay(root.turn, [{ tag: "alert", text: msg }], [])
        onUpChanged: { root.setPodState(up ? "idle" : "alert"); if (!up) root.indicators = ({}); }
        onIndicator: (kind, on) => root.indicators = Object.assign({}, root.indicators, { [kind]: on })
        onPanel: (id, kind, title, content, math) => {
            if (kind === "editor") root.openDraft(id, title, content);
            else if (kind === "document") root.openDocument(title, content, math);
            else if (kind === "chart" || kind === "image" || kind === "video" || kind === "weather" || kind === "visual") root.openChart(content);
        }
    }

    // Dragging the Pod's body, in either mode, moves that mode's spot (PodSpots).
    //   idle --press--> pressed --move past dragThreshold--> dragging
    //   pressed --release--> idle: a click (docked: resume)
    //   dragging --release / cancel--> idle: the spot stays where it was dropped and is saved
    // A mode change cancels the gesture. No drag starts mid-flight.
    readonly property real dragThreshold: 6
    property var grab: null  // null (idle) | { phase: "pressed" | "dragging", press: point, start: point }
    function drag(event, p) {
        const phase = grab ? grab.phase : "idle";
        switch (event + ":" + phase) {
        case "press:idle":
            if ((mode === "active" || mode === "docked") && !fly.running)
                // Copy x/y: a stored QML point stays a live reference to spots[mode], so the start
                // would follow the Pod and every move would add the whole drag distance again.
                grab = { phase: "pressed", press: Qt.point(p.x, p.y), start: Qt.point(spots[mode].x, spots[mode].y) };
            break;
        case "move:pressed":
            if (Math.hypot(p.x - grab.press.x, p.y - grab.press.y) < dragThreshold) break;
            grab = Object.assign({}, grab, { phase: "dragging" });
            // fall through
        case "move:dragging":
            spots.move(mode, Qt.point(grab.start.x + p.x - grab.press.x, grab.start.y + p.y - grab.press.y));
            break;
        case "release:pressed":
            grab = null;
            if (mode === "docked" || mode === "away") send("summon");
            break;
        case "release:dragging":
        case "cancel:dragging":
            grab = null;
            break;
        case "cancel:pressed":
            grab = null;
            break;
        }
    }

    IpcHandler {
        target: "pod"
        function summon(): void { root.send("summon"); }
        function dock(): void { root.send("dock"); }
        // Super + /: summon, or send an active Pod to its corner (2026-12-08 user: step away while Pod works, read later).
        function toggle(): void { root.send(root.mode === "active" || root.mode === "away" ? "dock" : "summon"); }
        function dismiss(): void { root.send("dismiss"); }
        function uiState(): string { return root.mode; }
        function log(): void { root.toggleLog(); }
        // Dev only: whether the dialog box holds the keyboard.
        function hasKeyboard(): bool { return root.focused; }
        // Dev only: send a query as if typed, and show the context that goes with it.
        function debugQuery(text: string): void { if (root.mode === "active" && root.phase === "input") root.submit(text); }
        function contextJson(): string { return JSON.stringify(root.summonContext); }
        // Dev only: 送出 the bunker draft as it stands (test instances; Ctrl+Enter is not sent from scripts).
        function debugSubmitDraft(): void { if (root.draftId !== "") root.submitDraft(draftPanel.editedText); }
        // Dev only: choose an option by id, as if picked with the keys (test instances; never `run` on a real daemon).
        function debugChoose(id: string): void {
            const i = root.options.findIndex(o => o.id === id);
            if (root.phase === "options" && i >= 0) { root.optionIndex = i; root.choose(); }
        }
        // Dev only: show an animation state until the daemon sends the next one.
        function debugState(state: string): void { root.setPodState(state); }
        // Dev only: press Enter on the dialog (next segment), as if typed.
        function debugAdvance(): void { if (root.phase !== "input" && root.phase !== "options") root.advance(); }
        function phase(): string { return root.phase; }
        // Dev only: put a mode's spot (body centre, window px) through the same clamp and save as a drag.
        function debugMove(mode: string, x: real, y: real): void {
            if (mode !== "active" && mode !== "docked") return;
            spots.move(mode, Qt.point(x, y));
        }
        function resetPositions(): void { spots.reset(); }
        // Dev only: show or hide an indicator as if the daemon had sent it.
        function debugChart(content: string): void { root.openChart(content); }
        function debugIndicator(kind: string, on: bool): void { root.indicators = Object.assign({}, root.indicators, { [kind]: on }); }
        function spotsJson(): string {
            return JSON.stringify({ active: spots.active, docked: spots.docked, custom: spots.custom });
        }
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
        // While Pod is up, the pointer on it takes the keyboard (#313, KeySink); docked or hidden, never.
        WlrLayershell.keyboardFocus: root.mode === "active" || root.mode === "away" ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
        WlrLayershell.namespace: "pod-assistant"
        // Only the Pod takes input here (the box is its own window), so a click anywhere else reaches
        // that window. While the Pod is held, the whole window does, so a fast drag never slips off the body.
        mask: Region { item: root.grab ? outside : root.mode === "hidden" || root.mode === "leaving" ? nothing : podHit }

        // Above a bottom reserved strip (a bottom bar), so the docked Pod does not sit on it.
        // Hyprland's reserved is [left, top, right, bottom].
        readonly property int bottomInset: Hyprland.monitorFor(screen)?.lastIpcObject?.reserved?.[3] ?? 0

        Item { id: nothing; width: 0; height: 0 }
        KeySink { id: podSink; onKey: event => root.strayKey(event); onTyped: t => root.strayText(t); onComposing: t => box.strayPreedit = t }

        Item { id: outside; anchors.fill: parent }

        // Defaults: active at the left of the box, just above it; docked in the bottom-right corner.
        PodSpots {
            id: spots
            area: Qt.size(win.width, win.height)
            body: Qt.size(pod.bodyW, pod.bodyH)
            dockScale: pod.dockScale
            activeDefault: Qt.point((win.width - boxWin.implicitWidth) / 2 + pod.width / 2,
                                    win.height - boxWin.margins.bottom - boxWin.implicitHeight - pod.height / 2)
            dockedDefault: Qt.point(win.width - margin - pod.bodyW * pod.dockScale / 2,
                                    win.height - win.bottomInset - margin - pod.bodyH * pod.dockScale / 2)
            readonly property real margin: 16
        }

        // The Pod lives outside the stage so it can fly between its active and docked spots, shrinking
        // to dockScale on the way. The view is larger than the Pod itself; podHit is the Pod's body
        // (bodyW × bodyH around the view's centre, idle sway included), scaled.
        PodView {
            id: pod
            quiet: root.mode === "docked" || root.mode === "away"  // the user is elsewhere: fewer frames (#316)
            readonly property real dockScale: 0.6
            readonly property real bodyW: 170
            readonly property real bodyH: 210
            visible: root.mode !== "hidden"
            width: 300; height: 260
            x: spots.active.x + (spots.docked.x - spots.active.x) * root.flight - width / 2
            y: spots.active.y + (spots.docked.y - spots.active.y) * root.flight - height / 2
            scale: 1 - (1 - dockScale) * root.flight
            podState: root.animState
            opacity: root.presence
            Behavior on opacity { NumberAnimation { duration: 150 } }
            onGone: root.send("gone")
        }
        // Network: a badge on the Pod's shoulder, at full strength even while away.
        Rectangle {
            id: netBadge
            visible: root.indicators.network === true
            x: pod.x + pod.width / 2 + pod.bodyW * pod.scale / 2 - 8
            y: pod.y + (pod.height - pod.bodyH * pod.scale) / 2 - 6
            width: netLabel.width + 16; height: 24; radius: 12
            color: Theme.bg; border.color: Theme.accent; border.width: 1
            Text {
                id: netLabel
                anchors.centerIn: parent
                text: "⇅ 連網中"; color: Theme.accent
                font.family: Theme.face; font.pixelSize: 13
            }
            // Not parent.visible: inside the animation `parent` is the badge's parent, which is always visible,
            // so the pulse ran (and redrew the full-screen window at ~160 fps) even while hidden.
            SequentialAnimation on opacity {
                running: netBadge.visible; loops: Animation.Infinite
                NumberAnimation { to: 0.55; duration: 600 }
                NumberAnimation { to: 1; duration: 600 }
            }
        }
        // Docked: still working, or an answer is waiting (readyNote). Left of the Pod, so it never covers it.
        Rectangle {
            id: readyBadge
            readonly property bool waiting: root.readyNote === "處理中"
            readonly property color tone: root.readyNote === "警告待讀" ? Theme.alert : Theme.accent
            visible: root.readyNote !== "" && !fly.running
            x: pod.x + pod.width / 2 - pod.bodyW * pod.scale / 2 - width - 10
            y: pod.y + pod.height / 2 - height / 2
            width: readyRow.width + 22; height: 30
            color: waiting ? Theme.bg : tone
            onWaitingChanged: opacity = 1
            border.color: tone; border.width: 1
            Row {
                id: readyRow
                anchors.centerIn: parent
                spacing: 8
                Rectangle {
                    width: 8; height: 8; anchors.verticalCenter: parent.verticalCenter
                    color: readyBadge.waiting ? Theme.accent : Theme.bg
                    RotationAnimation on rotation { running: readyBadge.visible && readyBadge.waiting; from: 0; to: 360; duration: 1600; loops: Animation.Infinite }
                }
                Text {
                    text: root.readyNote; anchors.verticalCenter: parent.verticalCenter
                    color: readyBadge.waiting ? Theme.accent : Theme.bg
                    font.family: Theme.face; font.pixelSize: 14; font.letterSpacing: 2
                }
            }
            // Ready: a slow breath, enough to catch the eye at the edge of the screen without blinking at the user.
            SequentialAnimation on opacity {
                running: readyBadge.visible && !readyBadge.waiting; loops: Animation.Infinite
                NumberAnimation { to: 0.7; duration: 1100; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 1100; easing.type: Easing.InOutSine }
            }
        }
        // Recording: a red dot in the top-right corner of the screen, whatever the Pod is doing.
        Rectangle {
            visible: root.indicators.record === true
            anchors { top: parent.top; right: parent.right; margins: 14 }
            anchors.topMargin: (Hyprland.monitorFor(win.screen)?.lastIpcObject?.reserved?.[1] ?? 0) + 14  // below a top bar
            width: 14; height: 14; radius: 7
            color: Theme.alert
        }

        Item {
            id: podHit
            width: pod.bodyW * pod.scale; height: pod.bodyH * pod.scale
            x: pod.x + (pod.width - width) / 2
            y: pod.y + (pod.height - height) / 2

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                cursorShape: root.grab?.phase === "dragging" ? Qt.ClosedHandCursor
                           : root.mode === "docked" ? Qt.PointingHandCursor : Qt.OpenHandCursor
                function at(mouse) { return mapToItem(null, mouse.x, mouse.y) }
                onPressed: mouse => root.drag("press", at(mouse))
                onPositionChanged: mouse => root.drag("move", at(mouse))
                onReleased: mouse => root.drag("release", at(mouse))
                onCanceled: root.drag("cancel")
                // Double-click in active mode puts both spots back. (Docked, the first click already resumes.)
                onDoubleClicked: if (root.mode === "active" && !fly.running) spots.reset()
            }
        }
    }
    // The dialog box, in its own layer window so it can hold the keyboard on its own (see takeKeyboard).
    // Mapped while active or away, and until its fade-out ends; unmapped for one frame to re-take focus.
    PanelWindow {
        id: boxWin
        screen: win.screen
        visible: (root.mode === "active" || root.mode === "away" || box.opacity > 0) && !root.remapping
        color: "transparent"
        anchors.bottom: true
        margins.bottom: 40
        implicitWidth: Math.min(1100, win.width - 80)
        implicitHeight: Math.max(120, box.contentHeight)  // #291：一行的回答不留一大塊空白（原本 180）
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand
        WlrLayershell.namespace: "pod-assistant-box"

        Item {
            id: stage
            anchors.fill: parent
            focus: true

            Keys.onEscapePressed: root.send("dismiss")
            // Ctrl+H: the log (history) of this summon; Ctrl+D: to the corner, even mid-answer; the answer waits there (readyNote).
            Shortcut { sequence: "Ctrl+H"; onActivated: root.toggleLog() }
            Shortcut { sequence: "Ctrl+D"; onActivated: root.send("dock") }
            Keys.onPressed: event => root.boxKey(event)

            DialogBox {
                id: box
                opacity: root.mode === "active" || root.mode === "away" ? root.presence : 0
                visible: opacity > 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
                anchors.fill: parent
                inputMode: root.phase === "input" && root.statusLine === ""
                busy: root.phase === "busy"
                statusLine: root.statusLine
                prefix: root.current ? root.tagNames[root.current.tag] : ""
                sourceNote: root.current ? (root.sourceNames[root.current.source] || root.current.note || "") : ""
                step: root.segments.length > 1 && root.current ? (root.segIndex + 1) + "／" + root.segments.length : ""
                shownText: root.current ? root.current.text.substring(0, root.shown) : ""
                math: root.current && root.current.math ? root.current.math : ({})
                lineDone: root.lineDone
                options: root.phase === "options" ? root.options : []
                optionIndex: root.optionIndex
                onSubmitted: text => root.submit(text)
                onEscaped: root.send("dismiss")
            }
        }
    }

    // Where the dialog box is on screen: the cards sit above its right end.
    readonly property rect boxRect: Qt.rect((win.width - boxWin.implicitWidth) / 2, win.height - boxWin.margins.bottom - boxWin.implicitHeight,
                                            boxWin.implicitWidth, boxWin.implicitHeight)

    PodPanel {
        id: chartPanel
        screen: win.screen
        visible: root.chart !== null && (root.mode === "active" || root.mode === "away")
        title: root.chart ? root.panelTitle(root.chart) : ""
        chart: root.chart && ["image", "video", "weather", "visual"].indexOf(root.chart.kind) < 0 ? root.chart : null
        visual: root.chart && root.chart.kind === "visual" ? root.chart : null
        weather: root.chart && root.chart.kind === "weather" ? root.chart : null
        image: root.chart && (root.chart.kind === "image" || root.chart.kind === "video") ? root.chart : null
        takesKeys: false
        dock: root.boxRect
        wide: 0.3; maxWidth: 560; tall: 320
        presence: root.presence
        onDismissed: root.chart = null
        // A card the model chose (#327): as tall as its content, up to 560 px (taller scrolls)
        onVisualHeightChanged: if (visualHeight > 0) { tall = Math.min(560, Math.max(160, visualHeight + 84)); reset(); place(); }
        onStrayKey: event => root.strayKey(event)
        onStrayText: t => root.strayText(t)
        onStrayPreedit: t => box.strayPreedit = t
    }

    // The other cards go left of an open chart, so both stay readable.
    readonly property rect cardRect: chart === null ? boxRect
        : Qt.rect(boxRect.x, boxRect.y, boxRect.width - chartPanel.pw - 14, boxRect.height)

    PodPanel {
        id: logPanel
        dock: root.cardRect
        screen: win.screen
        visible: root.logOpen && (root.mode === "active" || root.mode === "away")
        title: "這次的對話（Ctrl+H 關閉）"
        body: root.logText
        presence: root.presence
        onDismissed: root.toggleLog()
        Shortcut { sequence: "Ctrl+H"; onActivated: root.toggleLog() }
        onLinkActivated: link => {
            const m = /^panel:(\d+)$/.exec(link);
            if (m && root.log[+m[1]] && root.log[+m[1]].who === "panel") {
                root.openChart(root.log[+m[1]].content, true);
                // beside the log, not on top of it
                chartPanel.py = logPanel.py;
                chartPanel.px = Math.max(0, logPanel.px - chartPanel.pw - 14);
            }
        }
    }

    PodPanel {
        id: draftPanel
        dock: root.cardRect
        screen: win.screen
        editable: true
        visible: root.draftId !== "" && (root.mode === "active" || root.mode === "away")
        title: root.draftTitle
        presence: root.presence
        onSubmitted: text => root.submitDraft(text)
        onDismissed: root.cancelDraft()
    }

    PodPanel {
        id: docPanel
        dock: root.cardRect
        screen: win.screen
        visible: root.docOpen && (root.mode === "active" || root.mode === "away")
        title: root.docTitle + "（Esc 關閉）"
        body: root.docBody
        followEnd: false
        presence: root.presence
        onDismissed: root.closeDocument()
    }
}
