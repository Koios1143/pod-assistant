import QtQuick
import QtMultimedia
import Quickshell
import Quickshell.Wayland

// A card beside the dialog box for content that does not suit it (design.md §4.8): the full log of this
// summon, the bunker preview (editable), long explanations and charts. It helps the box, so it stays small:
// by default it sits just above the box's right end (2026-12-08 user: the information is an aid, not
// something that covers the screen), translucent while the user is not in it.
// A layer window, so Hyprland never tiles it; mapping it takes the keyboard (OnDemand) unless takesKeys
// is off (a chart: the box keeps Enter). Drag the title bar to move it, the corner to resize it.
PanelWindow {
    id: root

    property string title: ""
    property string body: ""             // rich text; the owner escapes anything untrusted
    // Editable: plain text the user may change, loaded once with edit(); 送出 hands back what is there.
    property bool editable: false
    property string submitLabel: "送出"
    // The caret starts at the end, below the # notes, so what the user types is sent.
    function edit(text) { editor.text = text; editor.cursorPosition = editor.length; }
    readonly property alias editedText: editor.text
    signal submitted(string text)
    property bool followEnd: true        // keep the last line in view as body grows
    property var chart: null             // protocol.Chart: drawn by PodChart instead of the text
    property var image: null             // protocol.ImageFigure: a local picture, its caption and where it came from
    property var visual: null            // protocol.VisualFigure: a card the model chose (PodVisual, #327)
    readonly property real visualHeight: visual ? visualView.contentHeight : 0
    property var weather: null           // protocol.WeatherFigure: drawn by PodWeather (icons, now and three days)
    readonly property bool video: image !== null && image.kind === "video"   // an explain-clips animation: muted, looping
    property bool takesKeys: true
    // The dialog box in screen px (x, y, width, height): the card's default spot is above its right end.
    property rect dock: Qt.rect(0, 0, 0, 0)
    property real wide: 0.34             // default width, as a share of the screen (capped at maxWidth)
    property real maxWidth: 620
    property real tall: 440
    property real presence: 1            // the owner's translucency while the user works elsewhere
    readonly property bool focused: frame.Window.active
    // A card that does not take keys itself (a chart, a picture, the weather) still takes the keyboard when the pointer is on it
    // (Hyprland's focus follows the mouse, #313) and hands every key to the box.
    signal strayKey(var event)
    signal strayText(string text)
    signal strayPreedit(string text)
    signal dismissed()
    signal linkActivated(string link)      // a link in the rich text body (the log's 「▸ 再看一次」, #314)

    // Position and size in screen px, kept for this summon only like the Pod's spots (§4.7).
    property real px: -1
    property real py: -1
    function defaultW() { return Math.round(Math.min(maxWidth, screen.width * wide)); }
    function defaultH() { return Math.round(Math.max(220, Math.min(tall, dock.y - 24 - screen.height * 0.06))); }
    property real pw: defaultW()
    property real ph: defaultH()
    function place() {
        if (px < 0) {
            px = Math.round(dock.width > 0 ? dock.x + dock.width - pw : (screen.width - pw) / 2);
            py = Math.round(dock.width > 0 ? dock.y - ph - 14 : screen.height * 0.08);
        }
        px = Math.max(0, Math.min(px, screen.width - pw));
        py = Math.max(0, Math.min(py, screen.height - ph));
    }
    function reset() { px = -1; py = -1; pw = defaultW(); ph = defaultH(); }
    onVisibleChanged: if (visible) place()

    // Full screen and transparent; only the card takes input (mask). Moving or resizing the card moves an item inside a
    // window that never moves, like the Pod's own window. Before (#272), the card was its own small layer window and a
    // drag changed its margins on every mouse event: Hyprland re-placed the window each time and the card lagged and
    // jittered (user, 2026-12-08: 「額外開啟的介面在拖拉上很不順暢」).
    color: "transparent"
    anchors { top: true; left: true; right: true; bottom: true }
    mask: Region { item: frame }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand
    WlrLayershell.namespace: "pod-assistant-panel"

    Rectangle {
        id: frame
        x: root.px; y: root.py
        width: root.pw; height: root.ph
        // Quieter while the user is elsewhere: readable, not shouting.
        opacity: root.presence * (root.focused || hover.hovered ? 1 : 0.94)
        Behavior on opacity { NumberAnimation { duration: 150 } }
        color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.97)
        border.color: Theme.frameSoft; border.width: 1
        HoverHandler { id: hover }

        // Corner brackets outside the frame (#290): the card reads as a NieR panel, not a plain box; they brighten while
        // the card is in use and stay faint otherwise, so the card still does not call for attention.
        Repeater {
            model: [[0, 0], [1, 0], [0, 1], [1, 1]]
            delegate: Item {
                required property var modelData
                readonly property bool atRight: modelData[0] === 1
                readonly property bool atBottom: modelData[1] === 1
                width: 12; height: 12
                x: atRight ? frame.width - 7 : -5
                y: atBottom ? frame.height - 7 : -5
                opacity: root.focused || hover.hovered ? 0.9 : 0.45
                Behavior on opacity { NumberAnimation { duration: 150 } }
                Rectangle { width: 12; height: 2; color: Theme.accent; y: parent.atBottom ? 10 : 0 }
                Rectangle { width: 2; height: 12; color: Theme.accent; x: parent.atRight ? 10 : 0 }
            }
        }
        focus: root.takesKeys
        KeySink { enabled: !root.takesKeys; focus: !root.takesKeys; onKey: event => root.strayKey(event); onTyped: t => root.strayText(t); onComposing: t => root.strayPreedit(t) }
        Keys.onEscapePressed: root.dismissed()
        Keys.onPressed: event => {
            if (root.editable && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
                root.submitted(editor.text); event.accepted = true;
            }
        }

        // Title bar: drag to move.
        Rectangle {
            id: bar
            width: parent.width; height: 32
            color: Theme.bg2
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.rail }
            // Same header as the dialog box (#222): a thin accent line on top, a small square and the spaced title
            Rectangle { width: parent.width; height: 2; color: Theme.accent; opacity: 0.7 }
            // A faint diagonal hatch at the right of the title bar, like the NieR menus' panel headers (#290)
            Canvas {
                anchors { right: parent.right; rightMargin: 44; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
                width: 90
                opacity: 0.35
                onPaint: {
                    const c = getContext("2d"); c.reset();
                    c.strokeStyle = Theme.rail; c.lineWidth = 1;
                    for (let x = -height; x < width; x += 6) { c.beginPath(); c.moveTo(x, height); c.lineTo(x + height, 0); c.stroke(); }
                }
            }
            Row {
                anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
                spacing: 10
                Rectangle { width: 8; height: 8; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Text { text: root.title; color: Theme.accent; font.family: Theme.face; font.pixelSize: 13; font.letterSpacing: 2 }
            }
            Text {
                id: close
                anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                text: "✕"; color: closeArea.containsMouse ? Theme.selInk : Theme.muted
                font.pixelSize: 16
                MouseArea { id: closeArea; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; onClicked: root.dismissed() }
            }
            MouseArea {
                anchors { fill: parent; rightMargin: 40 }
                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                property point start
                property point origin
                onPressed: mouse => { start = mapToItem(null, mouse.x, mouse.y); origin = Qt.point(root.px, root.py); }
                onPositionChanged: mouse => {
                    const p = mapToItem(null, mouse.x, mouse.y);
                    root.px = origin.x + p.x - start.x; root.py = origin.y + p.y - start.y;
                    root.place();
                }
            }
        }

        // A picture (a page screenshot, a Wikipedia image): fitted into the card; the line below says where it is from,
        // and a click there opens the source in the browser.
        Item {
            visible: root.image !== null
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 14 }
            // A thin frame around the picture itself, not the whole area, so it reads as one object;
            // filled, so a transparent logo does not show the desktop through it.
            Rectangle {
                x: pic.x + (pic.width - pic.paintedWidth) / 2 - 1; y: pic.y + (pic.height - pic.paintedHeight) / 2 - 1
                width: pic.paintedWidth + 2; height: pic.paintedHeight + 2
                color: Theme.sel; border.color: Theme.rail; border.width: 1
                visible: pic.status === Image.Ready && !root.video
            }
            Image {
                id: pic
                anchors { top: parent.top; left: parent.left; right: parent.right; bottom: caption.top; bottomMargin: 8 }
                visible: !root.video
                source: root.image && !root.video ? "file://" + root.image.path : ""
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                smooth: true; mipmap: true
            }
            // A clip loops without sound; a click pauses or plays it.
            Video {
                id: clip
                visible: root.video
                anchors.fill: pic
                source: root.video ? "file://" + root.image.path : ""
                fillMode: VideoOutput.PreserveAspectFit
                muted: true
                loops: MediaPlayer.Infinite
                autoPlay: true
                // autoPlay only covers the first source; a second clip in the same card has to be started.
                onSourceChanged: if (source != "") Qt.callLater(play)
                MouseArea { anchors.fill: parent; onClicked: clip.playbackState === MediaPlayer.PlayingState ? clip.pause() : clip.play() }
            }
            Item {
                id: caption
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: 20
                Text {
                    anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                    width: parent.width - openLink.width - 16
                    elide: Text.ElideMiddle
                    text: root.image ? (root.video ? root.image.source + "（點畫面暫停／播放）" : root.image.source) : ""
                    color: Theme.muted; font.family: Theme.face; font.pixelSize: 12
                }
                Text {
                    id: openLink
                    visible: root.image !== null && /^https?:/.test(root.image.source)
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    text: "▸ 在瀏覽器開啟"
                    color: linkArea.containsMouse ? Theme.selInk : Theme.accent
                    font.family: Theme.face; font.pixelSize: 13
                    MouseArea { id: linkArea; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; onClicked: Qt.openUrlExternally(root.image.source) }
                }
            }
        }

        PodChart {
            visible: root.chart !== null
            chart: root.chart
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 18; topMargin: 14 }
        }

        PodVisual {
            id: visualView
            visible: root.visual !== null
            visual: root.visual
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 18; topMargin: 14 }
        }

        PodWeather {
            visible: root.weather !== null
            weather: root.weather
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 18; topMargin: 14 }
        }

        Flickable {
            id: flick
            visible: root.chart === null && root.image === null && root.weather === null && root.visual === null
            anchors { top: bar.bottom; left: parent.left; right: parent.right; bottom: footer.top; margins: 16 }
            contentWidth: width; contentHeight: root.editable ? editor.contentHeight + 8 : text.contentHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            onContentHeightChanged: if (root.followEnd) contentY = Math.max(0, contentHeight - height)

            TextEdit {
                id: text
                visible: !root.editable
                width: flick.width
                readOnly: true
                selectByMouse: true
                persistentSelection: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.RichText
                color: Theme.ink; selectionColor: Theme.accent; selectedTextColor: Theme.bg
                font.family: Theme.face; font.pixelSize: 16
                text: root.body
                onLinkActivated: link => root.linkActivated(link)
                HoverHandler { cursorShape: text.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                Keys.onEscapePressed: root.dismissed()
            }
            TextEdit {
                id: editor
                visible: root.editable
                focus: root.editable
                width: flick.width
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                color: Theme.ink; selectionColor: Theme.accent; selectedTextColor: Theme.bg
                font.family: Theme.mono; font.pixelSize: 15
                Keys.onEscapePressed: root.dismissed()
                Keys.onPressed: event => {
                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
                        root.submitted(editor.text); event.accepted = true;
                    }
                }
                // Keep the caret in view while typing.
                onCursorRectangleChanged: {
                    if (cursorRectangle.y < flick.contentY) flick.contentY = cursorRectangle.y;
                    else if (cursorRectangle.y + cursorRectangle.height > flick.contentY + flick.height)
                        flick.contentY = cursorRectangle.y + cursorRectangle.height - flick.height;
                }
            }
        }

        // Editable only: 送出 (Ctrl+Enter) and 取消 (Esc).
        Item {
            id: footer
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: root.editable ? 48 : 0
            visible: root.editable
            Rectangle { width: parent.width; height: 1; color: Theme.rail }
            Row {
                anchors { right: parent.right; rightMargin: 28; verticalCenter: parent.verticalCenter }
                spacing: 18
                Repeater {
                    model: [{ id: "submit", label: root.submitLabel + "（Ctrl+Enter）" }, { id: "cancel", label: "取消（Esc）" }]
                    delegate: Text {
                        required property var modelData
                        text: "▸ " + modelData.label
                        color: area.containsMouse ? Theme.selInk : modelData.id === "submit" ? Theme.accent : Theme.muted
                        font.family: Theme.face; font.pixelSize: 16
                        MouseArea {
                            id: area; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true
                            onClicked: if (parent.modelData.id === "submit") root.submitted(editor.text); else root.dismissed()
                        }
                    }
                }
            }
        }

        // Bottom-right grip: drag to resize.
        Text {
            anchors { right: parent.right; bottom: parent.bottom; margins: 3 }
            text: "◢"; color: Theme.rail; font.pixelSize: 14
            MouseArea {
                anchors.fill: parent; anchors.margins: -6
                cursorShape: Qt.SizeFDiagCursor
                property point start
                property size origin
                onPressed: mouse => { start = mapToItem(null, mouse.x, mouse.y); origin = Qt.size(root.pw, root.ph); }
                onPositionChanged: mouse => {
                    const p = mapToItem(null, mouse.x, mouse.y);
                    root.pw = Math.max(360, Math.min(root.screen.width - root.px, origin.width + p.x - start.x));
                    root.ph = Math.max(220, Math.min(root.screen.height - root.py, origin.height + p.y - start.y));
                }
            }
        }
    }
}
