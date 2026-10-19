import QtQuick
import QtQuick3D
import QtQuick3D.AssetUtils
import Quickshell

// Primary Pod view. Fails to load when QtQuick3D is missing, and PodView falls back.
Item {
    id: root
    property string podState: "idle"
    readonly property var m: PodMotion.of(podState)
    readonly property bool broken: loader.status === RuntimeLoader.Error

    property real phase: 0
    property real spin: 0
    FrameAnimation {
        running: root.visible
        onTriggered: {
            root.phase += frameTime * root.m.bobHz * 2 * Math.PI;
            root.spin += frameTime * root.m.spinDps;
        }
    }

    View3D {
        anchors.fill: parent
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }

        PerspectiveCamera { position: Qt.vector3d(0, 0, 260); clipNear: 10; clipFar: 2000 }
        DirectionalLight { eulerRotation.x: -25; eulerRotation.y: -30; brightness: 1.6 }
        DirectionalLight { eulerRotation.x: 10; eulerRotation.y: 150; brightness: 0.5 }

        Node {
            id: pivot
            readonly property real unit: 100
            y: Math.sin(root.phase) * root.m.bobAmp * 200
            x: root.m.shake ? Math.sin(root.phase * 22) * root.m.shake * 200 : 0
            eulerRotation.z: Math.sin(root.phase * 0.7) * root.m.tilt
            eulerRotation.y: root.m.spinDps ? root.spin : Math.sin(root.phase * 0.5) * root.m.swayYaw

            RuntimeLoader {
                id: loader
                source: "file://" + Quickshell.shellPath("../assets/nier_automata_pod_042.glb")
                // RuntimeLoader.bounds stays zero under Quickshell, so the size comes from the glb's
                // POSITION accessor min/max after its root node's Z-up to Y-up rotation.
                readonly property real modelHeight: 5.72
                readonly property vector3d modelCenter: Qt.vector3d(-0.317, -0.233, 0)
                scale: Qt.vector3d(1, 1, 1).times(pivot.unit * 2.0 / modelHeight)
                position: modelCenter.times(-scale.x)
                eulerRotation.y: -90
            }
        }
    }
}
