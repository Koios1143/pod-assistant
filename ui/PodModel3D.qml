import QtQuick
import QtQuick3D
import "pod3d"

// Primary Pod view: the generated Pod (tools/ui/gen_pod_qml.sh) driven by PodClipPlayer. Fails to
// load when QtQuick3D or QtQuick.Timeline is missing, and PodView falls back to the 2D placeholder.
Item {
    id: root
    property string podState: "idle"
    // Enter and exit fly 1.6-1.8 units, which still ends inside this view, so the Pod fades out
    // between these distances (model units) from its rest position.
    property real fadeFrom: 1.0
    property real fadeTo: 1.8
    signal gone()

    function enter() { player.playOnce("enter") }
    function leave() { player.playOnce("exit") }
    function confirm() { player.playOnce("confirm") }

    // 1 model unit (the Pod's height) is drawn this many pixels tall.
    readonly property real unitPx: 173

    // Much larger than this item and centred on it, so enter and exit fly beyond the resting box.
    View3D {
        id: view
        anchors.centerIn: parent
        width: 1000; height: 760
        opacity: {
            const p = pod.bodyNode.position;
            const d = Math.sqrt(p.x * p.x + p.y * p.y + p.z * p.z);
            const k = Math.max(0, Math.min(1, (d - root.fadeFrom) / (root.fadeTo - root.fadeFrom)));
            return 1 - k * k * (3 - 2 * k);
        }
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }

        PerspectiveCamera {
            fieldOfView: 60
            z: view.height / (root.unitPx * 2 * Math.tan(fieldOfView * Math.PI / 360))
            clipNear: 0.05; clipFar: 50
        }
        DirectionalLight { eulerRotation.x: -25; eulerRotation.y: -30; brightness: 1.6 }
        DirectionalLight { eulerRotation.x: 10; eulerRotation.y: 150; brightness: 0.5 }

        Pod { id: pod }
    }

    PodClipPlayer {
        id: player
        clips: pod.clips
        podState: root.podState
        onFinished: clip => { if (clip === "exit") root.gone() }
    }
}
