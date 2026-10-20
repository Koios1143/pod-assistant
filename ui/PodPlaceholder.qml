import QtQuick

// 2D stand-in for PodModel3D: the same interface, procedural motion from PodMotion instead of clips.
Item {
    id: root
    property string podState: "idle"
    signal gone()

    function enter() {}
    function leave() { Qt.callLater(root.gone) }
    function confirm() {}

    readonly property var m: PodMotion.of(podState)

    property real phase: 0
    property real spin: 0
    FrameAnimation {
        running: root.visible
        onTriggered: {
            root.phase += frameTime * root.m.bobHz * 2 * Math.PI;
            root.spin += frameTime * root.m.spinDps;
        }
    }

    Item {
        id: body
        width: parent.width * 0.5; height: width * 1.25
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.5 - height / 2 + Math.sin(root.phase) * root.m.bobAmp * parent.height
           + (root.m.shake ? Math.sin(root.phase * 22) * root.m.shake * parent.height : 0)
        rotation: Math.sin(root.phase * 0.7) * root.m.tilt
        transform: Rotation {
            origin.x: body.width / 2; origin.y: body.height / 2
            axis { x: 0; y: 1; z: 0 }
            angle: root.m.spinDps ? root.spin : Math.sin(root.phase * 0.5) * root.m.swayYaw
        }

        Rectangle {
            anchors.fill: parent; radius: width * 0.18
            gradient: Gradient {
                GradientStop { position: 0; color: "#3a3730" }
                GradientStop { position: 1; color: "#1f1d19" }
            }
            border.color: Theme.rail; border.width: 2
        }
        Rectangle {
            width: parent.width * 0.34; height: width; radius: width / 2
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.3
            color: root.podState === "alert" ? Theme.alert : Theme.accent
            Behavior on color { ColorAnimation { duration: 200 } }
        }
    }
}
