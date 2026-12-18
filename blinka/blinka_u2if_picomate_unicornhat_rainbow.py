# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Rainbow swirl on a Pimoroni Unicorn HAT, to compare NeoPixel speed.

What it shows
-------------
A rainbow spins around the centre of the HAT for a set time, then the script
prints how many frames per second Blinka's u2if driver managed. The pattern
moves with the clock, not the frame count, so every version of Blinka draws
the same animation. Only the smoothness changes.

On old code, Blinka's u2if driver sleeps 100 ms after every NeoPixel write,
so the swirl moves in jumps. adafruit/Adafruit_Blinka#1174 (branch
u2if-neopixel-timeouts in freemansoft/Adafruit_Blinka) waits only as long as
the strip needs, and the swirl spins smoothly.

Measured on a Pico on macOS, 10 s each:

* Old code, main at 0571572: 9.3 frames/s
* New code, u2if-neopixel-timeouts: 134 frames/s

blinka_u2if_picomate_unicornhat_neopixel_test.py, which writes only one lit
LED per frame, reports 130-155 frames/s depending on the u2if firmware build.

Hardware
--------
* A Raspberry Pi Pico (RP2040) running u2if firmware, on a DeskPi PicoMate.
* A Pimoroni Unicorn HAT (8 x 8 = 64 WS2812 LEDs), wired as in
  blinka_u2if_picomate_unicornhat.py:
    - HAT pin 12 (GPIO18, data) -> Pico GP2 (PicoMate connector 2)
    - HAT 5V                    -> a separate 5 V supply, or Pico VBUS
    - HAT GND                   -> the supply's GND and the PicoMate's GND

Running it
----------
Needs: pip install adafruit-circuitpython-neopixel hidapi pyserial

Blinka uses u2if only when BLINKA_U2IF is set. PYTHONPATH picks which copy of
Blinka's src runs. The first argument labels the output; the second is how
many seconds to run (default 10).

    # old code: main as of 0571572, before the NeoPixel changes
    git worktree add --detach /tmp/blinka-old 0571572
    BLINKA_U2IF=1 PYTHONPATH=/tmp/blinka-old/src python blinka_u2if_picomate_unicornhat_rainbow.py OLD 10

    # new code: branch u2if-neopixel-timeouts checked out in the Blinka repository
    BLINKA_U2IF=1 PYTHONPATH=<Adafruit_Blinka>/src python blinka_u2if_picomate_unicornhat_rainbow.py NEW 10

With more than one u2if board plugged in, also set BLINKA_U2IF_SERIAL_NUMBER
to the board's USB serial number.
"""

import math
import sys
import time

import board
import neopixel

LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"
SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
BRIGHTNESS = 0.25  # keeps the current draw low
SPIN = 0.8  # turns per second


def xy(x, y):
    """LED index of grid position (x, y).

    The Unicorn HAT's LEDs zig-zag: even rows run right to left, odd rows
    left to right. Copied from blinka_u2if_picomate_unicornhat.py.
    """
    return y * 8 + (7 - x) if y % 2 == 0 else y * 8 + x


def hue(h):
    """Fully saturated colour for a hue from 0 to 1, wrapping around."""
    h = (h % 1.0) * 6
    i, f = int(h), h - int(h)
    rise, fall = int(255 * f), int(255 * (1 - f))
    return [
        (255, rise, 0),
        (fall, 255, 0),
        (0, 255, rise),
        (0, fall, 255),
        (rise, 0, 255),
        (255, 0, fall),
    ][i]


# Each LED's place in the swirl: its angle around the centre plus its
# distance from it, so the colours curl outwards.
OFFSETS = {
    xy(x, y): math.atan2(y - 3.5, x - 3.5) / (2 * math.pi)
    + math.hypot(x - 3.5, y - 3.5) / 5
    for y in range(8)
    for x in range(8)
}

pixels = neopixel.NeoPixel(board.GP2, 64, brightness=BRIGHTNESS, auto_write=False)

start = time.monotonic()
frames = 0
while (now := time.monotonic() - start) < SECONDS:
    for index, offset in OFFSETS.items():
        pixels[index] = hue(offset - now * SPIN)
    pixels.show()
    frames += 1

pixels.fill(0)
pixels.show()
pixels.deinit()
print(f"{LABEL}: {frames} frames in {SECONDS:g} s = {frames / SECONDS:.1f} frames/s")
