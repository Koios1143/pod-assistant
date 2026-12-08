import QtQuick
import Quickshell
import Quickshell.Io

// Socket client for schema/protocol.md. While the daemon is down, the socket is recreated every 2s:
// toggling Socket.connected on a failed socket does not retry.
Item {
    id: root

    property bool up: false
    property bool want: true
    // POD_SOCKET points a test instance at another daemon (e.g. pod-dev serve --fake --socket …).
    readonly property string path: Quickshell.env("POD_SOCKET") || Quickshell.env("XDG_RUNTIME_DIR") + "/pod/daemon.sock"

    signal say(string turn, var segments, var options)
    signal podState(string pod)
    signal daemonError(string message)
    signal indicator(string kind, bool on)
    signal panel(string id, string kind, string title, string content, var math)

    function send(obj) {
        const s = holder.item;
        if (!s || !s.connected) return;
        s.write(JSON.stringify(obj) + "\n");
        s.flush();
    }
    // context: the pod-summon snapshot (schema/protocol.md `query.context`); omitted when empty
    function query(text, context) {
        const m = { type: "query", text: text };
        if (context && Object.keys(context).length > 0) m.context = context;
        send(m);
    }
    function choose(turn, opt)  { send({ type: "choose", turn: turn, option: opt }) }
    function ack(turn, index)   { send({ type: "ack", turn: turn, index: index }) }
    function dismiss()          { send({ type: "dismiss" }) }
    function panelSubmit(id, content) { send({ type: "panel_submit", id: id, content: content }) }
    function panelCancel(id)    { send({ type: "panel_cancel", id: id }) }

    Loader {
        id: holder
        active: root.want
        sourceComponent: Socket {
            path: root.path
            connected: true
            onConnectedChanged: {
                root.up = connected;
                if (connected) root.send({ type: "hello", client: "ui", version: 1 });
            }
            parser: SplitParser {
                onRead: line => {
                    var m;
                    try { m = JSON.parse(line); } catch (e) { return; }
                    if (m.type === "say") root.say(m.turn, m.segments, m.options || []);
                    else if (m.type === "state") root.podState(m.pod);
                    else if (m.type === "error") root.daemonError(m.message);
                    else if (m.type === "indicator") root.indicator(m.kind, m.on === true);
                    else if (m.type === "panel") root.panel(m.id, m.kind, m.title || "", m.content || "", m.math || ({}));
                }
            }
        }
    }

    Timer {
        interval: 2000; repeat: true; running: !root.up
        onTriggered: { root.want = false; Qt.callLater(() => root.want = true); }
    }
}
