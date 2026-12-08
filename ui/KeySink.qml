import QtQuick

// Keys typed while the pointer is on the Pod or on a card (#313). Hyprland's focus follows the mouse, so those
// windows take the keyboard on hover (OnDemand); this invisible input passes everything on to the dialog box:
// text — committed by the input method too, so 注音 works — as `typed`, other keys as `key`.
TextInput {
    id: sink
    signal key(var event)
    signal typed(string text)
    signal composing(string text)
    onPreeditTextChanged: sink.composing(preeditText)
    width: 1; height: 1; opacity: 0
    focus: true
    onTextChanged: if (text !== "") { const t = text; text = ""; sink.typed(t); }
    Keys.onPressed: event => sink.key(event)
}
