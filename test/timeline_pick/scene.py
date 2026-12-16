#!/usr/bin/env python3

from videocode import *

title = Text("Hello").fadeIn()
square = Square(side=1, fillColor=BLUE_C).opacity(0)
square.fadeIn()
circle = Circle(radius=0.5, fillColor=RED_B).opacity(0)
circle.fadeIn()
dot = Circle(radius=0.2).position(y=2).opacity(0)
dot.fadeIn()

wait(2)

ring = Circle(radius=0.3).position(y=-2).opacity(0)
ring.fadeIn()
near = [ring]
