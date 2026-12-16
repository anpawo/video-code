// The pictures inside a video clip on the timeline (#190): one frame of the
// clip every 120 px, so a clip is recognised before its name is read.
//
// The frame at a slot is the one the film PLAYS there — cuts, speed ramps and
// holds included — because the engine answers, not this file: the strip names
// a film frame and hands over the clip's playback, and image://clipframe maps
// it with the renderer's own code and decodes it off the UI thread
// (ClipFrameProvider, src/window/ThumbProvider.cpp).
//
// Fitted, not cropped. Each frame keeps its proportions at the bar's height,
// at the left of its slot, and the clip's colour shows between two. Cropped to
// fill 120 px, a vertical video became a stripe of its middle nobody could
// read, and the colour that says picked, lit or pointed had nowhere to show.
//
// Only the slots in view exist. A ten-minute clip at full zoom is thousands of
// slots; the strip makes the dozen on screen, and a scroll swaps them.
pragma ComponentBehavior: Bound

import QtQuick

Item {
    id: strip

    // The clip's playback as the scene model gives it, percent-encoded once
    // for the address; "" for anything that is not a video.
    required property string playback
    // The film second at the strip's left edge, and the zoom.
    required property real start
    required property real pxPerSecond
    required property real fps
    // What of the strip is on screen, in its own coordinates.
    required property real viewLeft
    required property real viewWidth

    // Measured on the screen, so a zoom changes which frames are shown, never
    // how far apart they are.
    readonly property int spacing: 120

    readonly property real framesPerSlot: spacing / Math.max(pxPerSecond, 0.001) * fps

    // The frames asked for sit on a grid that only changes by octaves of zoom:
    // the largest power of two that fits in a slot. A frame at a slot is the
    // first grid frame at or after the slot's start, so it is still a frame of
    // that slot, and a zoom inside one octave asks again for frames already
    // decoded instead of a new frame every step of the slider.
    readonly property int grid: Math.pow(2, Math.floor(Math.log(Math.max(1, framesPerSlot)) / Math.LN2))

    // The first and last film frames under the strip. Rounding a slot's frame
    // up onto the grid must not carry the last one past the clip's end.
    readonly property int head: Math.max(0, Math.round(start * fps))
    readonly property int tail: head + Math.max(0, Math.floor(width / Math.max(pxPerSecond, 0.001) * fps) - 1)

    readonly property int firstSlot: Math.max(0, Math.floor(viewLeft / spacing))
    readonly property int lastSlot: Math.min(Math.ceil(width / spacing) - 1, Math.floor((viewLeft + viewWidth) / spacing))

    clip: true

    Repeater {
        model: strip.visible && strip.playback.length > 0 ? Math.max(0, strip.lastSlot - strip.firstSlot + 1) : 0

        Item {
            id: slot
            required property int index
            readonly property int at: strip.firstSlot + slot.index
            readonly property int frame: Math.min(strip.tail,
                strip.head + Math.ceil(slot.at * strip.framesPerSlot / strip.grid - 1e-6) * strip.grid)

            x: slot.at * strip.spacing
            width: strip.spacing
            height: strip.height

            Image {
                id: shot
                anchors.fill: parent
                visible: shot.status === Image.Ready
                asynchronous: true
                cache: true
                fillMode: Image.PreserveAspectFit
                horizontalAlignment: Image.AlignLeft
                // Twice the height it is drawn at, for a 2x screen: the decode
                // is asked for that size and no more.
                sourceSize.height: 2 * Math.ceil(strip.height)
                source: "image://clipframe/" + slot.frame + "/" + strip.playback
            }

            // The clip's name is written in white across the top of the bar,
            // over whatever frame is there. A shade under it keeps it legible on
            // a bright frame, and only where a frame is.
            Rectangle {
                visible: shot.visible
                width: shot.paintedWidth
                height: Math.min(18, strip.height)
                gradient: Gradient {
                    GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.55) }
                    GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.0) }
                }
            }
        }
    }
}
