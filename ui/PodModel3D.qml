import QtQuick
import QtQuick3D
import Quickshell

// Primary Pod view: a skin from ui/skins/ (POD_SKIN, default pod042) driven by PodClipPlayer.
// Emits failed() when the skin cannot load or has no idle clip, and PodView falls back to the 2D
// placeholder; the whole file also fails to load when QtQuick3D or QtQuick.Timeline is missing.
Item {
    id: root
    property string podState: "idle"
    property bool quiet: false              // docked: fewer frames (PodClipPlayer.fps, #316)
    readonly property string skin: Quickshell.env("POD_SKIN") || "pod042"
    // Enter and exit fly 1.6-1.8 units, which still ends inside this view, so the Pod fades out
    // between these distances (model units) from its rest position.
    property real fadeFrom: 1.0
    property real fadeTo: 1.8
    readonly property var pod: model.status === Loader3D.Ready ? model.item : null
    signal gone()
    signal failed()

    function enter() { player.item?.playOnce("enter") }
    function leave() { if (player.item) player.item.playOnce("exit"); else gone() }
    function confirm() { player.item?.playOnce("confirm") }

    // 1 model unit (the Pod's height) is drawn this many pixels tall.
    readonly property real unitPx: 173

    // Much larger than this item and centred on it, so enter and exit fly beyond the resting box.
    View3D {
        id: view
        anchors.centerIn: parent
        width: 1000; height: 760
        opacity: {
            if (!root.pod) return 0;
            const p = root.pod.bodyNode.position;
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

        Loader3D {
            id: model
            source: Qt.resolvedUrl("skins/" + root.skin + "/Model.qml")
            onStatusChanged: {
                if (status === Loader3D.Error) {
                    console.log("skin " + root.skin + " failed to load");
                    Qt.callLater(root.failed);  // after PodView has connected to this item
                } else if (status === Loader3D.Ready && !(item.clips && item.clips.idle && item.bodyNode)) {
                    console.log("skin " + root.skin + " has no idle clip or bodyNode");
                    Qt.callLater(root.failed);  // after PodView has connected to this item
                }
            }
        }
    }

    // Loader3D loads a local skin synchronously, so the player exists before the first enter().
    Loader {
        id: player
        active: root.pod !== null
        sourceComponent: PodClipPlayer {
            clips: root.pod.clips
            podState: root.podState
            quiet: root.quiet
            onFinished: clip => { if (clip === "exit") root.gone() }
        }
    }
}
