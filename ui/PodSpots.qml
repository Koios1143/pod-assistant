import QtQuick
import Quickshell
import Quickshell.Io

// Where the Pod's body centre sits in each mode ("active", "docked"), in window pixels.
// A spot the user dragged is absolute and overrides the layout's default; both are clamped so the
// body stays on screen. Dragged spots are saved under Quickshell's state dir and survive restarts.
Item {
    id: root

    property size area
    property size body
    property real dockScale: 1
    property point activeDefault
    property point dockedDefault

    // null = use the default.
    property var custom: ({ active: null, docked: null })

    readonly property point active: at("active")
    readonly property point docked: at("docked")

    function clamp(mode, p) {
        const s = mode === "docked" ? dockScale : 1;
        const hw = body.width * s / 2, hh = body.height * s / 2;
        return Qt.point(Math.max(hw, Math.min(area.width - hw, p.x)),
                        Math.max(hh, Math.min(area.height - hh, p.y)));
    }
    function at(mode) {
        const c = custom[mode];
        return clamp(mode, c ? Qt.point(c.x, c.y) : mode === "docked" ? dockedDefault : activeDefault);
    }
    // Live while dragging; save() once the drag ends.
    function move(mode, p) {
        const q = clamp(mode, p);
        const next = Object.assign({}, custom);
        next[mode] = { x: q.x, y: q.y };
        custom = next;
    }
    function save() { file.setText(JSON.stringify(custom)); }
    function reset() {
        custom = { active: null, docked: null };
        save();
    }

    FileView {
        id: file
        path: Quickshell.statePath("spots.json")
        blockLoading: true
        printErrors: false
        onLoaded: {
            try {
                const saved = JSON.parse(text());
                const spot = v => v && Number.isFinite(v.x) && Number.isFinite(v.y) ? { x: v.x, y: v.y } : null;
                root.custom = { active: spot(saved.active), docked: spot(saved.docked) };
            } catch (e) {
                console.warn("ignoring unreadable " + path + ": " + e);
            }
        }
    }
}
