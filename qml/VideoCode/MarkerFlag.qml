// The flag a `timestamp()` is drawn as: a triangle pointing at the moment, on
// the ruler and in the Markers pane alike, so the two read as the same mark.
import QtQuick

Canvas {
    id: root

    // The marker's colour, or the ruler's ink when the scene gave none.
    property color ink: Theme.inkDim

    // A Canvas paints once: a re-run that recolours the marker has to ask for
    // the paint again.
    onInkChanged: requestPaint()

    onPaint: {
        const ctx = getContext("2d");
        ctx.reset();
        ctx.fillStyle = root.ink;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(root.width, root.height / 2);
        ctx.lineTo(0, root.height);
        ctx.closePath();
        ctx.fill();
    }
}
