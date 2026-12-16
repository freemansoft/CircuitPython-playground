# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Pimoroni Blinkt demo for a Raspberry Pi Pico running u2if firmware.

The Blinkt's eight APA102 LEDs are DotStars, so they run on the Pico's
hardware SPI0. Wire the Blinkt (Raspberry Pi header numbering) to the Pico:

    Blinkt pin 2 or 4 (5V)        -> Pico VBUS (pin 40)
    Blinkt pin 6 (GND)            -> Pico GND  (pin 38)
    Blinkt pin 16 (GPIO23, data)  -> Pico GP19 / SPI0 MOSI (pin 25)
    Blinkt pin 18 (GPIO24, clock) -> Pico GP18 / SPI0 SCK  (pin 24)

Requires: pip install adafruit-circuitpython-dotstar
Blinka uses u2if only when BLINKA_U2IF is set; in PowerShell: $env:BLINKA_U2IF = 1
Press Ctrl+C to stop; the LEDs are turned off on exit.
"""

import time

import adafruit_dotstar
import board

NUM_PIXELS = 8

pixels = adafruit_dotstar.DotStar(
    board.SCK,
    board.MOSI,
    NUM_PIXELS,
    brightness=0.2,
    auto_write=False,
    baudrate=4000000,
)


def wheel(pos):
    """Return an (r, g, b) color for a position 0-255 on a color wheel."""
    pos %= 256
    if pos < 85:
        return (255 - pos * 3, pos * 3, 0)
    if pos < 170:
        pos -= 85
        return (0, 255 - pos * 3, pos * 3)
    pos -= 170
    return (pos * 3, 0, 255 - pos * 3)


def color_wipe(color, delay=0.05):
    """Light the LEDs one at a time in a single color."""
    for i in range(NUM_PIXELS):
        pixels[i] = color
        pixels.show()
        time.sleep(delay)


def rainbow(cycles=2, delay=0.01):
    """Scroll a rainbow across the strip."""
    for j in range(256 * cycles):
        for i in range(NUM_PIXELS):
            pixels[i] = wheel(i * 256 // NUM_PIXELS + j)
        pixels.show()
        time.sleep(delay)


def larson(color=(255, 0, 0), sweeps=4, delay=0.06):
    """Bounce a single LED with a fading tail back and forth."""
    tail = [1.0, 0.3, 0.08]
    path = list(range(NUM_PIXELS)) + list(range(NUM_PIXELS - 2, 0, -1))
    for _ in range(sweeps):
        for step in range(len(path)):
            pixels.fill((0, 0, 0))
            for k, level in enumerate(tail):
                pos = path[(step - k) % len(path)]
                pixels[pos] = tuple(int(c * level) for c in color)
            pixels.show()
            time.sleep(delay)


def breathe(color=(0, 0, 255), breaths=2, steps=40, delay=0.02):
    """Fade every LED up and down together."""
    for _ in range(breaths):
        for i in list(range(steps)) + list(range(steps, -1, -1)):
            level = i / steps
            pixels.fill(tuple(int(c * level) for c in color))
            pixels.show()
            time.sleep(delay)


try:
    while True:
        color_wipe((255, 0, 0))
        color_wipe((0, 255, 0))
        color_wipe((0, 0, 255))
        rainbow()
        larson()
        breathe()
except KeyboardInterrupt:
    pass
finally:
    pixels.fill((0, 0, 0))
    pixels.show()
    pixels.deinit()
