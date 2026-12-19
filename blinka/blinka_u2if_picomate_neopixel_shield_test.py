# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Exercise Blinka's u2if NeoPixel writes on an Adafruit NeoPixel Shield (5 x 8).

What it tests
-------------
Blinka's u2if driver (adafruit_blinka/microcontroller/rp2040_u2if) sends
NeoPixel data to a Raspberry Pi Pico running u2if firmware. Blinka 10.5.0
(adafruit/Adafruit_Blinka#1174) changed how it does that:

* The fixed 100 ms sleep after every write is replaced by a wait sized to the
  strip: about 30 us per pixel plus 0.3 ms for the LEDs to latch.
* The serial write and the waits for the u2if firmware's replies have time
  limits, so a stalled or unplugged board raises TimeoutError.
* Writing to a different pin moves the u2if firmware's NeoPixel output to that
  pin. Before 10.5.0, later writes to any other pin came out on the first pin.

This is blinka_u2if_picomate_unicornhat_neopixel_test.py sized for the shield:
40 LEDs, in 5 rows of 8 that all run the same way. It doesn't test the
timeouts, which need a board that stops responding.

Hardware
--------
* A Raspberry Pi Pico (RP2040) running u2if firmware, on a DeskPi PicoMate.
* An Adafruit NeoPixel Shield, 40 RGB LEDs in 5 rows of 8 (WS2812), wired to
  the same Pico pins as the Unicorn HAT in blinka_u2if_picomate_unicornhat.py:
    - shield data in (DIN) -> Pico GP2 (PicoMate connector 2)
    - shield 5V            -> a separate 5 V supply, or Pico VBUS
    - shield GND           -> the supply's GND and the PicoMate's GND
* GP3 must have nothing wired to it: phase 5 drives NeoPixel data out on it.

Running it
----------
Needs: pip install adafruit-blinka adafruit-circuitpython-neopixel hidapi pyserial

Blinka uses u2if only when BLINKA_U2IF is set. The first line printed shows
the Blinka driver file actually used. The optional argument labels the output.

    BLINKA_U2IF=1 python -u blinka_u2if_picomate_neopixel_shield_test.py

To run a Blinka checkout instead of the installed one, also set
PYTHONPATH=<Adafruit_Blinka>/src. On Windows PowerShell, set the variables
with $env:BLINKA_U2IF = 1 and $env:PYTHONPATH = "<path>\\src". With more
than one u2if board plugged in, also set BLINKA_U2IF_SERIAL_NUMBER to the
board's USB serial number.

A run takes about 30 s.

Phases and what to look for
---------------------------
1. Corners (3 s). Red top left (0, 0), green top right (7, 0), blue bottom
   left (0, 4), white bottom right (7, 4). Checks the wiring and the xy()
   mapping.
2. Speed (8 s). One white dot chases through LEDs 0..39 as fast as Blinka
   can write. Prints frames per second and show() times. Watch for doubled
   dots or stray LEDs. Measured on Dec 18, 2026 with Blinka 10.5.0 on
   macOS: 142 frames/s, show() median 6.1 ms.
3. Last frame after a burst (4 s hold). 60 red frames back to back, then one
   blue frame. The shield must end all BLUE. If writes didn't wait for the
   latch time, frames would run together and the last one could be lost.
4. Checkerboard after a burst (4 s hold). 60 changing frames, then a green
   and off checkerboard that must be exact, with no leftover colors.
5. Pin change (9 s). All green on GP2, then all red written to GP3, then all
   blue on GP2 again. With Blinka 10.5.0 or later the shield stays GREEN
   during 5b, then turns blue. Before 10.5.0 it turned RED during 5b,
   because the frame meant for GP3 came out on GP2.

At the end the LEDs are turned off and both pins are released.
"""

import statistics
import sys
import time

import board
import neopixel

# Imported only to print which copy of the driver runs.
import adafruit_blinka.microcontroller.rp2040_u2if.rp2040_u2if as driver_module

LABEL = sys.argv[1] if len(sys.argv) > 1 else "?"
N = 40  # LEDs on the Adafruit NeoPixel Shield, 5 rows of 8
BRIGHTNESS = 0.15  # keeps the current draw low; full white is several amps
SPEED_SECONDS = 8  # how long phase 2 runs
BURST_FRAMES = 60  # frames written back to back in phases 3 and 4
HOLD_SECONDS = 4  # how long phases 3 and 4 hold their final frame


def say(text):
    """Print a line with the run's label and the time, without buffering."""
    print(f"[{LABEL} {time.strftime('%H:%M:%S')}] {text}", flush=True)


def xy(x, y):
    """LED index of grid position (x, y).

    The shield's rows all run left to right, 8 LEDs each, unlike the
    Unicorn HAT's zig-zag.
    """
    return y * 8 + x


say(f"driver: {driver_module.__file__}")
pixels = neopixel.NeoPixel(board.GP2, N, brightness=BRIGHTNESS, auto_write=False)

# Phase 1: corners, to check wiring and orientation.
say("PHASE 1 (3 s): corners: red (0,0), green (7,0), blue (0,4), white (7,4)")
pixels.fill(0)
pixels[xy(0, 0)] = (255, 0, 0)
pixels[xy(7, 0)] = (0, 255, 0)
pixels[xy(0, 4)] = (0, 0, 255)
pixels[xy(7, 4)] = (255, 255, 255)
pixels.show()
time.sleep(3)

# Phase 2: speed. Each frame lights the next LED, so a lost or merged frame
# shows as a skip or a second lit LED. Only show() is timed, not the Python
# work of filling the buffer.
say(
    f"PHASE 2 ({SPEED_SECONDS} s): one white dot chasing through all {N} LEDs, "
    "as fast as it goes"
)
times = []
end = time.monotonic() + SPEED_SECONDS
i = 0
while time.monotonic() < end:
    pixels.fill(0)
    pixels[i % N] = (255, 255, 255)
    t0 = time.perf_counter()
    pixels.show()
    times.append(time.perf_counter() - t0)
    i += 1
say(
    f"  {len(times)} frames, {len(times) / SPEED_SECONDS:.1f} frames/s, show() "
    f"median {statistics.median(times) * 1000:.1f} ms, "
    f"max {max(times) * 1000:.1f} ms"
)

# Phase 3: frames back to back, then a different last frame. The LEDs only
# show a frame after the data line stays low for the latch time, so if a
# write started too soon the frames would run together and the last one
# could be lost.
say(
    f"PHASE 3 ({HOLD_SECONDS} s hold): {BURST_FRAMES} fast RED frames, then one "
    "BLUE frame. Shield must end all BLUE"
)
pixels.fill((255, 0, 0))
for _ in range(BURST_FRAMES):
    pixels.show()
pixels.fill((0, 0, 255))
pixels.show()
time.sleep(HOLD_SECONDS)

# Phase 4: frames that change every LED every time, then a fixed pattern that
# is easy to check by eye.
say(
    f"PHASE 4 ({HOLD_SECONDS} s hold): fast frames, then a CHECKERBOARD "
    "(green/off) that must be exact"
)
for k in range(BURST_FRAMES):
    for p in range(N):
        pixels[p] = ((p * 37 + k * 11) % 256, (p * 59) % 256, (k * 23) % 256)
    pixels.show()
for y in range(5):
    for x in range(8):
        pixels[xy(x, y)] = (0, 255, 0) if (x + y) % 2 == 0 else (0, 0, 0)
pixels.show()
time.sleep(HOLD_SECONDS)

# Phase 5: pin change. The u2if firmware drives one NeoPixel pin at a time.
# The new driver moves it to whichever pin a write is for; the old one kept
# the first pin, so the red frame for GP3 would light the shield on GP2.
say("PHASE 5a (3 s): all GREEN on GP2")
pixels.fill((0, 255, 0))
pixels.show()
time.sleep(3)
say("PHASE 5b (3 s): all RED written to GP3 (nothing wired). Shield should STAY GREEN")
other = neopixel.NeoPixel(board.GP3, N, brightness=BRIGHTNESS, auto_write=False)
other.fill((255, 0, 0))
other.show()
time.sleep(3)
say("PHASE 5c (3 s): all BLUE back on GP2")
pixels.fill((0, 0, 255))
pixels.show()
time.sleep(3)

# Turn the LEDs off and release both pins.
say("off")
pixels.fill(0)
pixels.show()
other.deinit()
pixels.deinit()
say("done")
