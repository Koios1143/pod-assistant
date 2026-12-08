import QtQuick
import Quickshell

// Chooses the Pod renderer. POD_FORCE_2D=1 forces the placeholder. Both renderers take `podState`,
// enter(), leave() and confirm(), and emit gone() once leave() is done.
Item {
    id: root
    property string podState: "idle"
    property bool quiet: false              // docked; the 3D renderer draws fewer frames (#316)
    readonly property bool force2d: Quickshell.env("POD_FORCE_2D") === "1"
    signal gone()

    function enter() { loader.item?.enter() }
    function leave() { if (loader.item) loader.item.leave(); else gone() }
    function confirm() { loader.item?.confirm() }

    Loader {
        id: loader
        anchors.fill: parent
        source: root.force2d ? "PodPlaceholder.qml" : "PodModel3D.qml"
        onStatusChanged: if (status === Loader.Error) {
            console.log("Pod 3D unavailable, using 2D placeholder");
            source = "PodPlaceholder.qml";
        }
        onLoaded: {
            item.podState = Qt.binding(() => root.podState);
            if (item.quiet !== undefined) item.quiet = Qt.binding(() => root.quiet);
        }
    }
    Connections {
        target: loader.item
        function onGone() { root.gone() }
        function onFailed() { loader.source = "PodPlaceholder.qml" }
        ignoreUnknownSignals: true
    }
}
