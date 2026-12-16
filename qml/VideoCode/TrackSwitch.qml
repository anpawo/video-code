// One switch of a track head: the eye, or the speaker.
//
// Not a decoration. A click writes the scene — `.opacity(0)` or `.mute()`
// straight after the call that made the element — and the switch reads back
// what the code says, so it is struck through exactly while the line carries
// the link. Faint at rest, like every other mark in the head; struck, it is
// the one thing in the column that says the clip is not what it would be.
import QtQuick
import QtQuick.Controls

Rectangle {
    id: root

    // "eye" or "speaker".
    property string mark: "eye"
    property bool off: false
    property string tip: ""

    signal toggled()

    readonly property color tint: hover.hovered ? Theme.ink : (root.off ? Theme.inkDim : Theme.inkFaint)

    width: 14
    height: 14
    radius: Theme.radiusSmall
    color: hover.hovered ? Theme.hover : "transparent"

    onTintChanged: eye.requestPaint()

    // An almond and its pupil, stroked at the weight the speaker is drawn at.
    Canvas {
        id: eye
        visible: root.mark === "eye"
        anchors.centerIn: parent
        width: 12
        height: 10

        onPaint: {
            const ctx = getContext("2d");
            ctx.reset();
            ctx.strokeStyle = root.tint;
            ctx.fillStyle = root.tint;
            ctx.lineWidth = 1.2;
            const middle = height / 2;
            ctx.beginPath();
            ctx.moveTo(0.6, middle);
            ctx.quadraticCurveTo(width / 2, middle - height * 0.7, width - 0.6, middle);
            ctx.quadraticCurveTo(width / 2, middle + height * 0.7, 0.6, middle);
            ctx.closePath();
            ctx.stroke();
            ctx.beginPath();
            ctx.arc(width / 2, middle, height * 0.2, 0, Math.PI * 2);
            ctx.fill();
        }
    }

    KindGlyph {
        visible: root.mark === "speaker"
        anchors.centerIn: parent
        kind: "volume"
        size: 10
        tint: root.tint
    }

    // Off is the mark struck through, the way every NLE draws it.
    Rectangle {
        visible: root.off
        anchors.centerIn: parent
        width: 1.5
        height: 12
        radius: 1
        rotation: -45
        color: root.tint
    }

    HoverHandler {
        id: hover
        cursorShape: Qt.PointingHandCursor
    }

    TapHandler { onTapped: root.toggled() }

    ToolTip.visible: hover.hovered && root.tip.length > 0
    ToolTip.delay: 400
    ToolTip.text: root.tip
}
