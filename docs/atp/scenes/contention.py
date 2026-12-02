#!/usr/bin/env python3

"""F23 — one trap the run names out loud, and one line order it no longer warns about."""

from videocode import *

# Two animations claiming Position:x over the same frames: the later call wins.
fight = Square(side=1, fillColor=BLUE_C, strokeColor=WHITE).position(-3, 1.5)
fight.moveTo(x=2, duration=1)
fight.moveBy(x=1, duration=1)

# A start= that reaches back behind a line written above it. The run says
# nothing here, on purpose: since S1 the order of these two lines no longer
# changes how this square moves — both orders give the same x — so the
# warning went.
late = Square(side=1, fillColor=rgba(240, 180, 90), strokeColor=WHITE).position(-3, -1.5)
late.moveTo(x=5, start=2, duration=1)
late.moveTo(x=2, duration=1)

wait(4)
