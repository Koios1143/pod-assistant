import QtQuick

// A line chart for a `panel kind="chart"` (protocol.Chart): the latest value large, the change over the
// period beside it, then the line. Hover shows the date and value under the pointer. Drawn with Canvas,
// in the box's palette (Theme), so it reads as part of Pod and not as a pasted image.
Item {
    id: root
    property var chart: null            // { title, unit, series: [{ label, points: [[x, y], …] }], source, digits }
    readonly property var pts: chart && chart.series.length ? chart.series[0].points : []
    readonly property int digits: chart ? chart.digits : 2
    readonly property real first: pts.length ? pts[0][1] : 0
    readonly property real last: pts.length ? pts[pts.length - 1][1] : 0
    readonly property real change: first ? (last - first) / first * 100 : 0
    readonly property real lo: pts.length ? Math.min.apply(null, pts.map(p => p[1])) : 0
    readonly property real hi: pts.length ? Math.max.apply(null, pts.map(p => p[1])) : 0
    property int hover: -1
    // function (plot plugin): x is a number, the headline is the formula, and the axes are drawn
    readonly property bool fn: chart !== null && chart.style === "function"

    function fmt(v) { return v.toFixed(digits); }
    function day(s) { const d = s.split("-"); return !fn && d.length === 3 ? (+d[1]) + "/" + (+d[2]) : s; }

    // Headline: the latest value, the change, the series label.
    Row {
        id: head
        anchors { left: parent.left; top: parent.top }
        spacing: 14
        Text {
            text: root.fn ? (root.hover >= 0 ? "x = " + root.pts[root.hover][0] + "　y = " + root.fmt(root.pts[root.hover][1]) : root.chart.series[0].label)
                : root.hover >= 0 ? root.fmt(root.pts[root.hover][1]) : root.fmt(root.last)
            color: Theme.selInk; font.family: Theme.mono; font.pixelSize: root.fn ? 22 : 30
        }
        Column {
            visible: !root.fn
            anchors.bottom: parent.bottom; anchors.bottomMargin: 4
            spacing: 2
            Text {
                text: root.hover >= 0 ? root.day(root.pts[root.hover][0]) + "　" + (root.chart ? root.chart.unit : "")
                    : (root.change >= 0 ? "▲ +" : "▼ ") + root.change.toFixed(1) + "%　" + (root.chart ? root.chart.unit : "")
                color: root.hover >= 0 ? Theme.muted : root.change >= 0 ? Theme.accent : Theme.alert
                font.family: Theme.face; font.pixelSize: 13; font.letterSpacing: 1
            }
            Text {
                text: root.chart && root.chart.series.length ? root.chart.series[0].label : ""
                color: Theme.muted; font.family: Theme.face; font.pixelSize: 12; font.letterSpacing: 2
            }
        }
    }

    Canvas {
        id: plot
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top; topMargin: 10; bottomMargin: 6 }
        readonly property real padL: 4
        readonly property real padR: 64       // room for the y labels on the right
        readonly property real padV: 10
        function xAt(i) { return padL + (width - padL - padR) * (root.pts.length > 1 ? i / (root.pts.length - 1) : 0.5); }
        function yAt(v) {
            const span = root.hi - root.lo || 1;
            return padV + (height - 2 * padV) * (1 - (v - root.lo) / span);
        }
        onPaint: {
            const c = getContext("2d");
            c.reset();
            const n = root.pts.length;
            if (n < 2) return;
            // Grid: min, middle, max, with their values at the right edge.
            c.font = "12px '" + Theme.mono + "'";
            for (const v of [root.hi, (root.hi + root.lo) / 2, root.lo]) {
                const y = Math.round(yAt(v)) + 0.5;
                c.strokeStyle = Theme.rail; c.globalAlpha = 0.5; c.lineWidth = 1;
                c.setLineDash([2, 4]);
                c.beginPath(); c.moveTo(padL, y); c.lineTo(width - padR + 6, y); c.stroke();
                c.setLineDash([]);
                c.globalAlpha = 1; c.fillStyle = Theme.muted;
                c.fillText(root.fmt(v), width - padR + 12, y + 4);
            }
            // Function: the axes where they fall inside the plot, solid like a ruler.
            if (root.fn) {
                c.strokeStyle = Theme.muted; c.globalAlpha = 0.8; c.lineWidth = 1;
                if (root.lo < 0 && root.hi > 0) { const y = Math.round(yAt(0)) + 0.5; c.beginPath(); c.moveTo(padL, y); c.lineTo(width - padR, y); c.stroke(); }
                const x0 = +root.pts[0][0], x1 = +root.pts[n - 1][0];
                if (x0 < 0 && x1 > 0) { const x = Math.round(padL + (width - padL - padR) * (-x0 / (x1 - x0))) + 0.5; c.beginPath(); c.moveTo(x, padV); c.lineTo(x, height - padV); c.stroke(); }
                c.globalAlpha = 1;
            }
            // Area under the line (a trend only), then the line.
            const grad = c.createLinearGradient(0, padV, 0, height);
            grad.addColorStop(0, Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.28));
            grad.addColorStop(1, Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0));
            c.beginPath(); c.moveTo(xAt(0), height);
            for (let i = 0; i < n; i++) c.lineTo(xAt(i), yAt(root.pts[i][1]));
            c.lineTo(xAt(n - 1), height); c.closePath();
            c.fillStyle = grad; if (!root.fn) c.fill();
            c.beginPath();
            // A function's jump across an asymptote (tan) is not part of the curve: lift the pen.
            const jump = (root.hi - root.lo) * 0.5;
            for (let i = 0; i < n; i++) {
                const brk = i === 0 || (root.fn && Math.abs(root.pts[i][1] - root.pts[i - 1][1]) > jump);
                brk ? c.moveTo(xAt(i), yAt(root.pts[i][1])) : c.lineTo(xAt(i), yAt(root.pts[i][1]));
            }
            c.strokeStyle = Theme.accent; c.lineWidth = 2; c.lineJoin = "round"; c.stroke();
            // The latest point: a small square like the box's header mark.
            c.fillStyle = Theme.selInk;
            if (!root.fn) c.fillRect(xAt(n - 1) - 4, yAt(root.last) - 4, 8, 8);
            // Hover: a vertical rule and a square on the line.
            if (root.hover >= 0) {
                const x = Math.round(xAt(root.hover)) + 0.5;
                c.strokeStyle = Theme.selInk; c.globalAlpha = 0.5; c.lineWidth = 1;
                c.beginPath(); c.moveTo(x, padV); c.lineTo(x, height - padV); c.stroke();
                c.globalAlpha = 1; c.fillStyle = Theme.accent;
                c.fillRect(x - 4.5, yAt(root.pts[root.hover][1]) - 4, 8, 8);
            }
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: root; function onPtsChanged() { plot.requestPaint(); } function onHoverChanged() { plot.requestPaint(); } }
        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            onPositionChanged: mouse => {
                const n = root.pts.length;
                if (n < 2) return;
                const t = (mouse.x - plot.padL) / (plot.width - plot.padL - plot.padR);
                root.hover = Math.max(0, Math.min(n - 1, Math.round(t * (n - 1))));
            }
            onExited: root.hover = -1
        }
    }

    // First and last date, and where the numbers came from.
    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 18
        Text {
            anchors.left: parent.left
            text: root.pts.length ? root.day(root.pts[0][0]) : ""
            color: Theme.muted; font.family: Theme.mono; font.pixelSize: 12
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.chart && root.chart.source ? "資料：" + root.chart.source : ""
            color: Theme.rail; font.family: Theme.face; font.pixelSize: 11
            elide: Text.ElideRight; width: Math.min(implicitWidth, parent.width - 120)
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: plot.padR
            text: root.pts.length ? root.day(root.pts[root.pts.length - 1][0]) : ""
            color: Theme.muted; font.family: Theme.mono; font.pixelSize: 12
        }
    }
}
