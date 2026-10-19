import QtQuick
import Quickshell

// Chooses the Pod renderer. POD_FORCE_2D=1 forces the placeholder.
Item {
    id: root
    property string podState: "idle"
    readonly property bool force2d: Quickshell.env("POD_FORCE_2D") === "1"

    function fallback() {
        console.log("Pod 3D unavailable, using 2D placeholder");
        loader.source = "PodPlaceholder.qml";
    }

    Loader {
        id: loader
        anchors.fill: parent
        source: root.force2d ? "PodPlaceholder.qml" : "PodModel3D.qml"
        onStatusChanged: if (status === Loader.Error) root.fallback()
        onLoaded: {
            item.podState = Qt.binding(() => root.podState);
            if (item.broken) root.fallback();
        }
    }

    // PodModel3D loads fine when QtQuick3D exists but the glb importer (assimp) does not.
    Connections {
        target: loader.item
        ignoreUnknownSignals: true
        function onBrokenChanged() { if (loader.item.broken) root.fallback() }
    }
}
