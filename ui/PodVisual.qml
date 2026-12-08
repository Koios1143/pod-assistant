import QtQuick

// A card the model chose to add to its answer (panel kind "visual", protocol.VisualFigure, #327): the model gives
// the structure — steps, a message sequence, a comparison, a table, a timeline, a tree — and this lays it out in
// Pod's palette. Taller content scrolls.
Flickable {
    id: root
    property var visual: null
    readonly property var block: visual ? visual.block : null
    readonly property string type: block ? block.type : ""
    clip: true
    contentWidth: width
    contentHeight: body.height + 8
    boundsBehavior: Flickable.StopAtBounds

    function plain(s) { return (s || "").replace(/^\s*\d+\s*[.、)）]\s*/, ""); }

    Item {
        id: body
        width: root.width
        height: loader.item ? loader.item.implicitHeight : 0
        Loader {
            id: loader
            width: parent.width
            sourceComponent: ({ steps: steps, sequence: sequence, compare: compare, table: table, timeline: timeline, tree: tree })[root.type] || null
        }
    }

    // Steps: numbered markers on a rail, label and a line of detail.
    Component {
        id: steps
        Column {
            spacing: 10
            Repeater {
                model: root.block.items
                delegate: Item {
                    required property var modelData
                    required property int index
                    width: root.width; height: Math.max(30, col.implicitHeight)
                    Rectangle {   // rail to the next step
                        visible: index < root.block.items.length - 1
                        x: 13; y: 28; width: 2; height: parent.height - 18; color: Theme.rail
                    }
                    Rectangle {
                        width: 28; height: 28; color: Theme.sel; border.color: Theme.accent; border.width: 1
                        Text { anchors.centerIn: parent; text: index + 1; color: Theme.accent; font.family: Theme.mono; font.pixelSize: 14 }
                    }
                    Column {
                        id: col
                        x: 42; width: parent.width - 42; spacing: 2
                        Text { width: parent.width; text: root.plain(modelData.label); color: Theme.selInk; font.family: Theme.face; font.pixelSize: 16; wrapMode: Text.Wrap }
                        Text { width: parent.width; visible: text !== ""; text: modelData.detail || ""; color: Theme.muted; font.family: Theme.face; font.pixelSize: 13; wrapMode: Text.Wrap }
                    }
                }
            }
        }
    }

    // Sequence: one column per party with a lifeline; each message an arrow between them, in order, label above.
    Component {
        id: sequence
        Item {
            id: seq
            readonly property var actors: root.block.actors
            readonly property real colW: root.width / actors.length
            readonly property real head: 40
            readonly property real rowH: 58
            implicitHeight: head + root.block.messages.length * rowH + 16
            function xOf(name) { return (actors.indexOf(name) + 0.5) * colW; }
            Repeater {
                model: seq.actors
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    x: index * seq.colW + 8; width: seq.colW - 16; height: 30
                    color: Theme.sel; border.color: Theme.accent; border.width: 1
                    Text { anchors.centerIn: parent; width: parent.width - 8; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                           text: modelData; color: Theme.selInk; font.family: Theme.face; font.pixelSize: 14 }
                }
            }
            Canvas {
                anchors.fill: parent
                onPaint: {
                    const c = getContext("2d"); c.reset();
                    c.strokeStyle = Theme.rail; c.lineWidth = 1; c.setLineDash([3, 4]);
                    for (const a of seq.actors) { const x = Math.round(seq.xOf(a)) + 0.5; c.beginPath(); c.moveTo(x, 30); c.lineTo(x, height - 4); c.stroke(); }
                    c.setLineDash([]); c.strokeStyle = Theme.accent; c.fillStyle = Theme.accent; c.lineWidth = 1.5;
                    root.block.messages.forEach((m, i) => {
                        const y = seq.head + i * seq.rowH + seq.rowH - 12, x1 = seq.xOf(m.from), x2 = seq.xOf(m.to), d = x2 > x1 ? 1 : -1;
                        c.beginPath(); c.moveTo(x1, y); c.lineTo(x2 - d * 2, y); c.stroke();
                        c.beginPath(); c.moveTo(x2, y); c.lineTo(x2 - d * 9, y - 5); c.lineTo(x2 - d * 9, y + 5); c.closePath(); c.fill();
                    });
                }
            }
            Repeater {
                model: root.block.messages
                delegate: Text {
                    required property var modelData
                    required property int index
                    readonly property real x1: seq.xOf(modelData.from)
                    readonly property real x2: seq.xOf(modelData.to)
                    x: Math.min(x1, x2) + 6; width: Math.abs(x2 - x1) - 12
                    y: seq.head + index * seq.rowH + seq.rowH - 16 - height
                    horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                    text: (index + 1) + ". " + modelData.label.replace(/\n/g, " ")
                    color: Theme.ink; font.family: Theme.face; font.pixelSize: 13
                }
            }
        }
    }

    // Compare: columns side by side, a header and points.
    Component {
        id: compare
        Row {
            spacing: 14
            Repeater {
                model: root.block.columns
                delegate: Column {
                    required property var modelData
                    width: (root.width - 14 * (root.block.columns.length - 1)) / root.block.columns.length
                    spacing: 6
                    Text { width: parent.width; text: modelData.name; color: Theme.accent; font.family: Theme.face; font.pixelSize: 16; font.bold: true; wrapMode: Text.Wrap }
                    Rectangle { width: parent.width; height: 1; color: Theme.rail }
                    Repeater {
                        model: modelData.points
                        delegate: Row {
                            required property var modelData
                            spacing: 6
                            Rectangle { y: 7; width: 5; height: 5; color: Theme.accent }
                            Text { width: (root.width - 14 * (root.block.columns.length - 1)) / root.block.columns.length - 12
                                   text: modelData; color: Theme.ink; font.family: Theme.face; font.pixelSize: 14; wrapMode: Text.Wrap }
                        }
                    }
                }
            }
        }
    }

    // Table: a header row and rows, equal columns.
    Component {
        id: table
        Column {
            readonly property real cw: root.width / root.block.header.length
            Row {
                Repeater {
                    model: root.block.header
                    delegate: Rectangle {
                        required property var modelData
                        width: parent.parent.cw; height: h.implicitHeight + 10; color: Theme.sel
                        Text { id: h; x: 6; y: 5; width: parent.width - 12; text: modelData; color: Theme.accent; font.family: Theme.face; font.pixelSize: 14; wrapMode: Text.Wrap }
                    }
                }
            }
            Repeater {
                model: root.block.rows
                delegate: Row {
                    id: rowItem
                    required property var modelData
                    required property int index
                    readonly property real rh: Math.max.apply(null, cells.map(t => t.implicitHeight)) + 10
                    property var cells: []
                    Repeater {
                        model: rowItem.modelData
                        delegate: Rectangle {
                            required property var modelData
                            width: rowItem.parent.cw; height: rowItem.rh
                            color: rowItem.index % 2 ? Qt.rgba(1, 1, 1, 0.03) : "transparent"
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.rail; opacity: 0.5 }
                            Text { id: cell; x: 6; y: 5; width: parent.width - 12; text: modelData; color: Theme.ink; font.family: Theme.face; font.pixelSize: 13; wrapMode: Text.Wrap
                                   Component.onCompleted: rowItem.cells = rowItem.cells.concat([cell]) }
                        }
                    }
                }
            }
        }
    }

    // Timeline: a vertical line, a dot per event, when and what.
    Component {
        id: timeline
        Column {
            spacing: 12
            Repeater {
                model: root.block.events
                delegate: Item {
                    required property var modelData
                    required property int index
                    width: root.width; height: Math.max(24, what.implicitHeight)
                    Rectangle { visible: index < root.block.events.length - 1; x: 95; y: 12; width: 1; height: parent.height + 12; color: Theme.rail }
                    Text { width: 84; horizontalAlignment: Text.AlignRight; text: modelData.when; color: Theme.accent; font.family: Theme.mono; font.pixelSize: 13; wrapMode: Text.Wrap }
                    Rectangle { x: 91; y: 6; width: 9; height: 9; radius: 5; color: Theme.accent }
                    Text { id: what; x: 110; width: parent.width - 110; text: modelData.what; color: Theme.ink; font.family: Theme.face; font.pixelSize: 14; wrapMode: Text.Wrap }
                }
            }
        }
    }

    // Tree: leaves side by side, each parent centred over its children, edges as elbows.
    Component {
        id: tree
        Item {
            id: tr
            readonly property var layout: {
                const nodes = root.block.nodes, kids = {}, pos = {};
                let rootId = "";
                for (const n of nodes) { if (!n.parent) rootId = n.id; else (kids[n.parent] = kids[n.parent] || []).push(n.id); }
                let leaf = 0, depth = 0;
                function place(id, d) {
                    depth = Math.max(depth, d);
                    const ch = kids[id] || [];
                    if (!ch.length) { pos[id] = { x: leaf++, d: d }; return pos[id].x; }
                    const xs = ch.map(c => place(c, d + 1));
                    pos[id] = { x: (xs[0] + xs[xs.length - 1]) / 2, d: d };
                    return pos[id].x;
                }
                place(rootId, 0);
                return { pos: pos, leaves: Math.max(1, leaf), depth: depth };
            }
            readonly property real colW: root.width / layout.leaves
            readonly property real rowH: 64
            implicitHeight: (layout.depth + 1) * rowH
            function cx(id) { return (layout.pos[id].x + 0.5) * colW; }
            function cy(id) { return layout.pos[id].d * rowH + 16; }
            Canvas {
                anchors.fill: parent
                onPaint: {
                    const c = getContext("2d"); c.reset(); c.strokeStyle = Theme.rail; c.lineWidth = 1.2;
                    for (const n of root.block.nodes) {
                        if (!n.parent || !tr.layout.pos[n.id]) continue;
                        const x1 = tr.cx(n.parent), y1 = tr.cy(n.parent) + 16, x2 = tr.cx(n.id), y2 = tr.cy(n.id) - 16, ym = (y1 + y2) / 2;
                        c.beginPath(); c.moveTo(x1, y1); c.lineTo(x1, ym); c.lineTo(x2, ym); c.lineTo(x2, y2); c.stroke();
                    }
                }
            }
            Repeater {
                model: root.block.nodes
                delegate: Rectangle {
                    required property var modelData
                    visible: tr.layout.pos[modelData.id] !== undefined
                    width: Math.min(tr.colW - 8, lbl.implicitWidth + 16); height: 32
                    x: visible ? tr.cx(modelData.id) - width / 2 : 0; y: visible ? tr.cy(modelData.id) - 16 : 0
                    color: modelData.parent ? Theme.sel : Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.18)
                    border.color: modelData.parent ? Theme.rail : Theme.accent; border.width: 1
                    Text { id: lbl; anchors.centerIn: parent; width: Math.min(implicitWidth, tr.colW - 16); elide: Text.ElideRight
                           text: modelData.label; color: Theme.selInk; font.family: Theme.face; font.pixelSize: 13 }
                }
            }
        }
    }
}
