#!/usr/bin/env python3

from videocode import *

square = Square(side=1, fillColor=BLUE_C).position(x=-2)
title = Text("Hello").fadeIn()
music = Sound("test/test.wav")

wait(1)
