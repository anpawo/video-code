#!/usr/bin/env python3

from videocode import *

title = Text("Hello").fadeIn()
square = Square(side=1, fillColor=BLUE_C).position(x=-2).wait(0.5).fadeIn()
pair = Circle(radius=0.2); other = Square(side=0.2)

wait(2)
