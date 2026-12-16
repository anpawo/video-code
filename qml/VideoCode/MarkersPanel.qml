// Every moment the scene named with `timestamp()`, as a list.
//
// The ruler already shows them, but a ruler shows only the stretch the zoom
// leaves on screen, and elides a name the moment two flags stand close. A list
// shows every one, whole, in the order the film reaches them — which is what
// Premiere's Markers panel is for, and what a click on a line is for: the
// playhead goes there.
//
// The rows are the Media bin's Details rows on purpose: one list shape in the
// whole shell, so nothing here has to be learnt twice.
pragma ComponentBehavior: Bound

import QtQuick

Item {
    id: root

    // The scene's markers as Main.qml shapes them: {at, n, line, file, color}.
    property var markers: []
    property real fps: 30
    property real playhead: 0

    signal picked(var mark)

    // The marker the playhead is on or has passed last — the line that is lit.
    // Half a frame of slack, the same as the marker keys: a playhead a jump has
    // just parked ON a marker reads as being at it, not a hair before it.
    readonly property int current: {
        const slack = 0.5 / (root.fps > 0 ? root.fps : 30);
        let found = -1;
        for (let i = 0; i < root.markers.length; i++)
            if (root.markers[i].at <= root.playhead + slack)
                found = i;
        return found;
    }

    // The ruler's own reading, minutes:seconds:frames, so a time read here is
    // the time read there.
    function timecode(seconds) {
        const rate = root.fps > 0 ? root.fps : 30;
        const whole = Math.floor(seconds);
        const f = Math.floor((seconds - whole) * rate + 1e-6);
        const two = (n) => String(n).padStart(2, "0");
        return two(Math.floor(whole / 60) % 60) + ":" + two(whole % 60) + ":" + two(f);
    }

    // The column names, in the bin's Details hand: small capitals, faint.
    component ColumnName: Text {
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.inkFaint
        font { family: Theme.ui; pixelSize: 9; letterSpacing: 0.6 }
    }

    Rectangle {
        id: heading
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 20
        color: Theme.rail

        ColumnName { x: 28; text: "NAME" }
        ColumnName { anchors { right: parent.right; rightMargin: 14 } text: "TIME" }

        Rectangle {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 1
            color: Theme.edge
        }
    }

    // A scene with no marker says how to make one, rather than showing an empty
    // column that could as well be a list that failed to load.
    Text {
        anchors { left: parent.left; right: parent.right; top: heading.bottom }
        anchors.margins: 14
        visible: root.markers.length === 0
        text: "No markers. Write timestamp(\"name\") in the scene to name a moment, "
              + "and color=… to paint its flag."
        wrapMode: Text.WordWrap
        color: Theme.inkFaint
        font.family: Theme.ui
        font.pixelSize: 11
    }

    ListView {
        id: rows
        anchors {
            left: parent.left; right: parent.right
            top: heading.bottom; bottom: parent.bottom
        }
        clip: true
        model: root.markers
        spacing: 0
        topMargin: 2

        delegate: Item {
            id: line
            required property var modelData
            required property int index
            width: ListView.view.width
            height: 24

            // The colour the scene gave the flag, or the ruler's ink when it
            // gave none — the same rule the flag on the ruler follows.
            readonly property color ink: line.modelData.color !== undefined && line.modelData.color.length > 0
                                         ? line.modelData.color : Theme.inkDim
            readonly property bool lit: line.index === root.current

            Rectangle {
                x: 4
                y: 1
                width: parent.width - 8
                height: 22
                radius: Theme.radiusSmall
                // The line the playhead is in is the accent's, which is what the
                // accent means here: what is live. Hover is the shell's tint.
                color: line.lit ? Theme.liveSoft : rowHover.hovered ? Theme.hover : "transparent"

                // The ruler's flag, at the size of a bin glyph, in the
                // marker's colour.
                MarkerFlag {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 11
                    width: 7; height: 9
                    ink: line.ink
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 28
                    width: parent.width - 26 - 76
                    text: line.modelData.n
                    color: line.lit || rowHover.hovered ? Theme.ink : Theme.inkDim
                    font.family: Theme.mono
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    text: root.timecode(line.modelData.at)
                    color: line.lit ? Theme.inkDim : Theme.inkFaint
                    font.family: Theme.mono
                    font.pixelSize: 10
                }

                HoverHandler {
                    id: rowHover
                    cursorShape: Qt.PointingHandCursor
                }
                TapHandler { onTapped: root.picked(line.modelData) }
            }
        }
    }
}
