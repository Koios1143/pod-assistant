import QtQuick

// A line icon for a weather condition (#311), drawn in Pod's palette instead of emoji: sun, partly, cloud, fog, rain,
// heavy, thunder, snow. Sun and highlights in the accent, clouds and precipitation in the ink.
Canvas {
    id: root
    property string kind: "cloud"
    property real stroke: Math.max(1.5, width / 22)
    onKindChanged: requestPaint()
    onWidthChanged: requestPaint()

    function cloud(c, cx, cy, s) {
        // a cloud of three arcs on a flat base, centred at (cx, cy), width ~ 2s
        c.beginPath();
        c.moveTo(cx - s, cy + s * 0.35);
        c.arc(cx - s * 0.45, cy + s * 0.05, s * 0.42, Math.PI * 0.75, Math.PI * 1.55);
        c.arc(cx + s * 0.05, cy - s * 0.2, s * 0.55, Math.PI * 1.15, Math.PI * 1.95);
        c.arc(cx + s * 0.6, cy + s * 0.08, s * 0.38, Math.PI * 1.45, Math.PI * 0.35);
        c.lineTo(cx - s, cy + s * 0.35);
        c.stroke();
    }
    function sun(c, cx, cy, r) {
        c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.stroke();
        for (let i = 0; i < 8; i++) {
            const a = i * Math.PI / 4;
            c.beginPath();
            c.moveTo(cx + Math.cos(a) * r * 1.45, cy + Math.sin(a) * r * 1.45);
            c.lineTo(cx + Math.cos(a) * r * 1.9, cy + Math.sin(a) * r * 1.9);
            c.stroke();
        }
    }
    function drops(c, cx, cy, s, n, len) {
        for (let i = 0; i < n; i++) {
            const x = cx - s * 0.55 + i * (s * 1.1 / Math.max(1, n - 1));
            c.beginPath(); c.moveTo(x, cy); c.lineTo(x - len * 0.35, cy + len); c.stroke();
        }
    }
    onPaint: {
        const c = getContext("2d");
        c.reset();
        const w = width, h = height, s = Math.min(w, h) * 0.36;
        c.lineWidth = stroke; c.lineCap = "round"; c.lineJoin = "round";
        const ink = Theme.ink, accent = Theme.accent;
        switch (kind) {
        case "sun":
            c.strokeStyle = accent; sun(c, w / 2, h / 2, s * 0.62); break;
        case "partly":
            c.strokeStyle = accent; sun(c, w * 0.38, h * 0.38, s * 0.42);
            c.strokeStyle = ink; cloud(c, w * 0.56, h * 0.6, s * 0.85); break;
        case "fog":
            c.strokeStyle = ink; cloud(c, w / 2, h * 0.4, s * 0.85);
            for (let i = 0; i < 3; i++) { c.beginPath(); c.moveTo(w * 0.2 + i * 4, h * (0.66 + i * 0.1)); c.lineTo(w * 0.8 - i * 4, h * (0.66 + i * 0.1)); c.stroke(); }
            break;
        case "rain":
            c.strokeStyle = ink; cloud(c, w / 2, h * 0.38, s * 0.9);
            c.strokeStyle = accent; drops(c, w / 2, h * 0.64, s * 0.9, 3, s * 0.32); break;
        case "heavy":
            c.strokeStyle = ink; cloud(c, w / 2, h * 0.36, s * 0.9);
            c.strokeStyle = accent; drops(c, w / 2, h * 0.6, s * 0.95, 4, s * 0.55); break;
        case "thunder":
            c.strokeStyle = ink; cloud(c, w / 2, h * 0.36, s * 0.9);
            c.strokeStyle = accent;
            c.beginPath(); c.moveTo(w * 0.53, h * 0.55); c.lineTo(w * 0.44, h * 0.72); c.lineTo(w * 0.54, h * 0.72); c.lineTo(w * 0.46, h * 0.9); c.stroke();
            break;
        case "snow":
            c.strokeStyle = ink; cloud(c, w / 2, h * 0.36, s * 0.9);
            c.strokeStyle = accent;
            for (let i = 0; i < 3; i++) {
                const x = w * (0.32 + i * 0.18), y = h * (0.7 + (i % 2) * 0.1), r = s * 0.13;
                for (let k = 0; k < 3; k++) { const a = k * Math.PI / 3; c.beginPath(); c.moveTo(x - Math.cos(a) * r, y - Math.sin(a) * r); c.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r); c.stroke(); }
            }
            break;
        default:
            c.strokeStyle = ink; cloud(c, w / 2, h / 2, s);
        }
    }
}
