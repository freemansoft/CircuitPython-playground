# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Pimoroni Unicorn HAT (8x8 WS2812) demo for a Raspberry Pi Pico running u2if
firmware, mounted on a DeskPi PicoMate.

The Unicorn HAT's data line is GPIO18 on a Raspberry Pi. This demo drives it
from GP2 instead, on PicoMate connector 2 (GP2/GP3) on the Pico island. GP2 is
not wired to any PicoMate module, and it keeps clear of the pins other u2if
uses on this board need:

    GP0, GP1            SPI display DC and reset (spi_sh1106_oled_display.py)
    GP4, GP5            u2if's I2C0, where the OLED goes if it is moved
    GP6, GP7            rotary encoder
    GP8, GP9            PDM microphone
    GP10 - GP13         u2if SPI1 (external SPI display)
    GP14, GP15          I2C1 sensor bus
    GP16, GP17          bundled OLED (I2C0 on the PicoMate)
    GP22                onboard RGB LED (NeoPixel)
    GP26, GP27, GP28    button, buzzer, PIR sensor

Wire the Unicorn HAT (Raspberry Pi header numbering) to the PicoMate:

    Unicorn HAT pin 2 or 4 (5V)       -> Pin 40 VBus on the pico header or separate power supply
    Unicorn HAT pin 6 (GND)           -> 5V supply GND and connector 2 GND
    Unicorn HAT pin 12 (GPIO18, data) -> connector 2 GP2 or pin 4 on the Pico header

The PicoMate's module connectors carry 3.3V, not 5V, so the HAT's 5V must
come from somewhere else, such as a separate 5V supply. Join that supply's
ground to the PicoMate's ground so the data signal has a common reference.
64 LEDs at full white can draw several amps, so size the supply for the
brightness you use.

u2if drives NeoPixels on one pin per program, set by the first write, so this
demo cannot also drive the PicoMate's own RGB LED on GP22.

u2if sends each frame over USB and waits for it to finish, so expect a
handful of frames per second rather than smooth animation.

Requires: pip install adafruit-circuitpython-neopixel
Blinka uses u2if only when BLINKA_U2IF is set. In PowerShell:
    $env:BLINKA_U2IF = 1
    python blinka_u2if_picomate_unicornhat.py
Press Ctrl+C to stop; the LEDs are turned off on exit.
"""

import math
import time

import board
import neopixel

DATA_PIN = board.GP2
WIDTH = 8
HEIGHT = 8
BRIGHTNESS = 0.15

pixels = neopixel.NeoPixel(
    DATA_PIN, WIDTH * HEIGHT, brightness=BRIGHTNESS, auto_write=False
)


def xy(x, y):
    """Map an (x, y) grid position to the HAT's zig-zag LED index.

    The LEDs run back and forth along each row. If the picture comes out
    mirrored or rotated for your mounting, change this function only.
    """
    if y % 2 == 0:
        return y * WIDTH + (WIDTH - 1 - x)
    return y * WIDTH + x


def wheel(pos):
    """Return an (r, g, b) color for a position 0-255 on a color wheel."""
    pos = int(pos) % 256
    if pos < 85:
        return (255 - pos * 3, pos * 3, 0)
    if pos < 170:
        pos -= 85
        return (0, 255 - pos * 3, pos * 3)
    pos -= 170
    return (pos * 3, 0, 255 - pos * 3)


def show_corners(seconds=3):
    """Light the corners so you can check the orientation of xy().

    Red is (0, 0), green is (7, 0), blue is (0, 7), white is (7, 7).
    """
    pixels.fill((0, 0, 0))
    pixels[xy(0, 0)] = (255, 0, 0)
    pixels[xy(WIDTH - 1, 0)] = (0, 255, 0)
    pixels[xy(0, HEIGHT - 1)] = (0, 0, 255)
    pixels[xy(WIDTH - 1, HEIGHT - 1)] = (255, 255, 255)
    pixels.show()
    time.sleep(seconds)


def diagonal_rainbow(frames=40):
    """Scroll a rainbow diagonally across the grid."""
    for frame in range(frames):
        for y in range(HEIGHT):
            for x in range(WIDTH):
                pixels[xy(x, y)] = wheel((x + y) * 16 + frame * 12)
        pixels.show()


def row_scan(color=(0, 180, 255)):
    """Sweep a bar down the rows, then across the columns."""
    for y in range(HEIGHT):
        pixels.fill((0, 0, 0))
        for x in range(WIDTH):
            pixels[xy(x, y)] = color
        pixels.show()
    for x in range(WIDTH):
        pixels.fill((0, 0, 0))
        for y in range(HEIGHT):
            pixels[xy(x, y)] = color
        pixels.show()


def plasma(frames=40):
    """Draw a moving plasma pattern."""
    for frame in range(frames):
        t = frame * 0.3
        for y in range(HEIGHT):
            for x in range(WIDTH):
                v = (
                    math.sin(x * 0.6 + t)
                    + math.sin(y * 0.6 - t)
                    + math.sin((x + y) * 0.4 + t)
                )
                pixels[xy(x, y)] = wheel((v + 3) * 42)
        pixels.show()


def ripple(frames=30):
    """Expand rings of color out from the center."""
    cx = (WIDTH - 1) / 2
    cy = (HEIGHT - 1) / 2
    for frame in range(frames):
        for y in range(HEIGHT):
            for x in range(WIDTH):
                d = math.hypot(x - cx, y - cy)
                level = (math.sin(d * 1.5 - frame * 0.6) + 1) / 2
                r, g, b = wheel(frame * 8)
                pixels[xy(x, y)] = (
                    int(r * level),
                    int(g * level),
                    int(b * level),
                )
        pixels.show()


try:
    show_corners()
    while True:
        diagonal_rainbow()
        row_scan()
        plasma()
        ripple()
except KeyboardInterrupt:
    pass
finally:
    pixels.fill((0, 0, 0))
    pixels.show()
    pixels.deinit()
