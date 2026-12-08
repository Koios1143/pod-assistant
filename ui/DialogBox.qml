import QtQuick

// Game-style dialog. Pure view: the owner supplies content and handles keys.
Item {
    id: root

    property string prefix: ""          // e.g. "報告"
    property string step: ""            // "2／3" when the answer has several segments (#224): how far along the reader is
    property string sourceNote: ""      // who wrote the segment when it is not Pod itself, e.g. "本地模型・未經確認"
    property string shownText: ""
    property var math: ({})             // LaTeX source as written → rendered PNG (Segment.math, daemon/mathtex.py)
    property bool lineDone: false       // whole segment visible
    property bool inputMode: false
    property bool busy: false
    property var options: []            // [{id,label}] shown after the last segment
    property int optionIndex: 0
    property string statusLine: ""      // non-empty replaces the dialog body (daemon down)
    readonly property alias input: input
    // Height the text plus options need; the owner keeps a minimum so short lines still look like a dialog box.
    readonly property real contentHeight: body.anchors.topMargin + line.height
        + (choices.visible ? choices.anchors.topMargin + choices.height : 0) + body.anchors.bottomMargin + 8
    signal submitted(string text)
    signal escaped()

    function focusInput() { input.forceActiveFocus() }

    // Daemon text is untrusted, so it is escaped before the one piece of markup goes in:
    // the command of a 「執行 …」 proposal is set in the mono face.
    // RichText collapses whitespace like HTML, so line breaks become <br>.
    // Runs of spaces are kept: command output lines its columns up with them.
    function esc(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
                .replace(/ {2,}/g, m => "&nbsp;".repeat(m.length)).replace(/\n/g, "<br>")
    }
    // Measured numbers (34%、11.3 GB、64°C) carry the answer of a status report: brighter and heavier than the words
    // around them (#223, docs/ui-rubric.md 01). Escaped text in, rich text out.
    function figures(html) {
        return html.replace(/(\d+(?:\.\d+)?(?:&nbsp;| )?(?:%|％|°C|GB|MB|KB|TB|GiB|MiB|W|RPM|小時|分鐘|秒|天))/g,
                            '<span style="color:' + Theme.selInk + '; font-weight:600">$1</span>');
    }
    // Formulas the daemon rendered: each source ($…$, $$…$$) becomes its picture once it is fully typed; until then the
    // TeX shows as typed. Placeholders keep the escaping and the figure styling away from the formula text.
    function withMath(s, render) {
        const keys = Object.keys(math || {}).filter(k => s.indexOf(k) >= 0);
        if (keys.length === 0) return render(s);
        keys.forEach((k, i) => { s = s.split(k).join("\u0001" + i + "\u0002"); });
        let html = render(s);
        keys.forEach((k, i) => {
            const display = k.startsWith("$$") || k.startsWith("\\[");
            const img = '<img src="file://' + math[k] + '" style="vertical-align: middle">';
            html = html.split("\u0001" + i + "\u0002").join(display ? "<br>" + img + "<br>" : img);
        });
        return html;
    }
    function styled(s) { return withMath(s, styledText); }
    function styledText(s) {
        // Several lines (a status report, command output): the summary line in the text face with its figures stressed,
        // the rest in the mono face so the columns stay aligned.
        if (s.indexOf("\n") >= 0 && /\n {2,}/.test(s)) {
            const cut = s.indexOf("\n");
            return figures(esc(s.slice(0, cut))) + "<br>" + '<font face="' + Theme.mono + '">' + esc(s.slice(cut + 1)) + "</font>";
        }
        const m = s.match(/^(執行 )([\s\S]*)$/);
        return m ? esc(m[1]) + '<font face="' + Theme.mono + '">' + esc(m[2]) + "</font>" : figures(esc(s))
    }
    function clearInput() { input.text = "" }
    // What the input method is composing in a KeySink while the pointer is on the Pod or a card (#313): shown after the text
    property string strayPreedit: ""
    // Keys that reached another Pod window (shell.strayKey, #313)
    function insertText(t) { input.insert(input.cursorPosition, t) }
    function backspace() { if (input.cursorPosition > 0) input.remove(input.cursorPosition - 1, input.cursorPosition) }
    function submitInput() { if (input.text.trim() !== "") root.submitted(input.text.trim()) }
    // Small and muted beside the prefix, so the answer still starts on the first line (design.md §4.5).
    function note() {
        return sourceNote === "" ? "" : '<span style="font-size:14px"><font color="' + Theme.muted + '">〔' + esc(sourceNote) + "〕</font></span>"
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.bg }
            GradientStop { position: 1; color: Theme.bg2 }
        }
        border.color: Theme.frameSoft; border.width: 1
    }
    Rectangle { x: 0; y: 0; width: parent.width; height: 2; color: Theme.accent; opacity: 0.7 }
    // Corner brackets like the cards' (#290), just inside the edges: the box's window is exactly its size.
    Repeater {
        model: [[0, 1], [1, 1]]
        delegate: Item {
            required property var modelData
            readonly property bool atRight: modelData[0] === 1
            width: 12; height: 12
            x: atRight ? root.width - 16 : 4
            y: root.height - 16
            opacity: 0.55
            Rectangle { width: 12; height: 2; color: Theme.accent; y: 10 }
            Rectangle { width: 2; height: 12; color: Theme.accent; x: parent.atRight ? 10 : 0 }
        }
    }
    Row {
        x: 28; y: 14; spacing: 10
        visible: !root.inputMode && root.statusLine === "" && !root.busy
        Rectangle { width: 10; height: 10; anchors.verticalCenter: parent.verticalCenter; color: root.prefix === "警告" ? Theme.alert : Theme.accent }
        Text { text: root.prefix; color: Theme.accent; font.family: Theme.face; font.pixelSize: 15; font.letterSpacing: 4 }
        Text { text: root.sourceNote; color: Theme.muted; font.family: Theme.face; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
    }
    Text {
        anchors { right: parent.right; rightMargin: 32 }
        y: 14
        visible: root.step !== "" && !root.inputMode && root.statusLine === "" && !root.busy
        text: root.step; color: Theme.muted; font.family: Theme.mono; font.pixelSize: 13; font.letterSpacing: 1
    }

    Item {
        id: body
        anchors { fill: parent; leftMargin: 28; rightMargin: 32; topMargin: root.inputMode ? 18 : 44; bottomMargin: 16 }

        Text {
            id: line
            visible: !root.inputMode
            width: parent.width
            wrapMode: Text.Wrap
            textFormat: Text.RichText
            font.family: Theme.face; font.pixelSize: 20; lineHeight: 1.3
            color: Theme.ink
            text: root.statusLine !== "" ? root.esc(root.statusLine)
                : (root.busy ? "…" : root.styled(root.shownText))
        }

        Row {
            id: choices
            visible: root.options.length > 0 && root.lineDone && !root.inputMode
            anchors { top: line.bottom; topMargin: 14; right: parent.right }
            spacing: 8
            Repeater {
                model: root.options
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    readonly property bool current: index === root.optionIndex
                    width: Math.max(96, lbl.implicitWidth + 36); height: 32
                    color: current ? Theme.sel : "transparent"
                    border.color: current ? Theme.accent : Theme.frameSoft; border.width: 1
                    Text {
                        id: lbl
                        anchors.centerIn: parent
                        text: (parent.current ? "▸ " : "") + modelData.label
                        font.family: Theme.face; font.pixelSize: 18
                        color: parent.current ? Theme.selInk : Theme.muted
                    }
                }
            }
        }

        Row {
            visible: root.inputMode
            spacing: 10
            width: parent.width
            Text {
                id: ask
                text: "詢問："; color: Theme.accent
                font.family: Theme.face; font.pixelSize: 20
            }
            Item {
                width: parent.width - ask.width - 10; height: ask.height
                Text {
                    visible: input.text.length === 0 && input.preeditText.length === 0 && root.strayPreedit.length === 0
                    text: "請輸入需求"; color: Theme.muted
                    font.family: Theme.face; font.pixelSize: 20
                }
                Text {
                    x: input.cursorRectangle.x + 2
                    visible: root.strayPreedit.length > 0
                    text: root.strayPreedit; font.underline: true
                    color: Theme.ink; font.family: Theme.face; font.pixelSize: 20
                }
                TextInput {
                    id: input
                    anchors.fill: parent
                    clip: true
                    color: Theme.ink; selectionColor: Theme.accent
                    font.family: Theme.face; font.pixelSize: 20
                    onAccepted: if (text.trim() !== "") root.submitted(text.trim())
                    Keys.onEscapePressed: root.escaped()
                    cursorDelegate: Rectangle {
                        width: 2; color: Theme.accent
                        SequentialAnimation on opacity {
                            loops: Animation.Infinite
                            NumberAnimation { to: 1; duration: 0 }
                            PauseAnimation { duration: 530 }
                            NumberAnimation { to: 0; duration: 0 }
                            PauseAnimation { duration: 530 }
                        }
                    }
                }
            }
        }
    }

    Text {
        id: more
        visible: root.lineDone && !root.inputMode && root.options.length === 0 && root.statusLine === ""
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: 18; bottomMargin: 10 }
        text: "▼"; color: Theme.accent; font.pixelSize: 14
        SequentialAnimation on opacity {
            running: more.visible; loops: Animation.Infinite
            NumberAnimation { to: 0.2; duration: 450 }
            NumberAnimation { to: 1; duration: 450 }
        }
    }
}
