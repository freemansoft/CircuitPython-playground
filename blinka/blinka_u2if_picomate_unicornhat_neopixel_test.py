# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Before-and-after check of Blinka's u2if NeoPixel writes on a Pimoroni Unicorn HAT.

What it tests
-------------
Blinka's u2if driver (adafruit_blinka/microcontroller/rp2040_u2if) sends
NeoPixel data to a Raspberry Pi Pico running u2if firmware. The branch
u2if-neopixel-timeouts changes how it does that:

* The fixed 100 ms sleep after every write is replaced by a wait sized to the
  strip: about 30 us per pixel plus 0.3 ms for the LEDs to latch. The firmware
  reports a write complete when it STARTS sending to the strip, so the next
  write must still wait for the pixels to go out and the line to stay low.
* The serial write and the waits for the firmware's replies have time limits,
  and the flush() that waited for the output to drain is gone. Before, a
  stalled or unplugged board could block forever; now it raises TimeoutError.
* Writing to a different pin moves the firmware's NeoPixel output to that pin.
  The old code set the pin up on the first write only, so later writes to any
  other pin still came out on the first pin.

This script runs the same phases on either version, so you can watch the HAT
and compare the printed timings. It doesn't test the timeouts, which need a
board that stops responding.

Versions compared
-----------------
"Old code" and "new code" below mean:

* Old code: Adafruit_Blinka main at commit 0571572 (2026-12-16, the merge of
  PR #1169), the last commit before these NeoPixel changes. Its NeoPixel
  write is the one added with u2if support in commit 7436f81 (2021-04-24),
  apart from #1167 and #1168 (December 2026) choosing the serial port on the
  same board as the HID device.
* New code: branch u2if-neopixel-timeouts in freemansoft/Adafruit_Blinka,
  started from 0571572 on 2026-12-16 and tested on that date.

Once the branch is merged, upstream main has the new code, so check out
0571572 to see the old behavior.

Hardware
--------
* A Raspberry Pi Pico (RP2040) running u2if firmware, on a DeskPi PicoMate.
* A Pimoroni Unicorn HAT (8 x 8 = 64 WS2812 LEDs), wired as in
  CircuitPython-playground/blinka/blinka_u2if_picomate_unicornhat.py:
    - HAT pin 12 (GPIO18, data) -> Pico GP2 (PicoMate connector 2)
    - HAT 5V                    -> a separate 5 V supply, or Pico VBUS
    - HAT GND                   -> the supply's GND and the PicoMate's GND
* GP3 must have nothing wired to it: phase 5 drives NeoPixel data out on it.

Running it
----------
Needs: pip install adafruit-circuitpython-neopixel hidapi pyserial

Blinka uses u2if only when BLINKA_U2IF is set. PYTHONPATH picks which copy of
Blinka's src runs, ahead of any installed one; the first line printed shows
the driver file actually used. The optional argument labels the output.

    # old code: main as of 0571572, before the NeoPixel changes
    git worktree add --detach /tmp/blinka-old 0571572
    BLINKA_U2IF=1 PYTHONPATH=/tmp/blinka-old/src python -u blinka_u2if_picomate_unicornhat_neopixel_test.py OLD

    # new code: branch u2if-neopixel-timeouts checked out in the Blinka repository
    BLINKA_U2IF=1 PYTHONPATH=<Adafruit_Blinka>/src python -u blinka_u2if_picomate_unicornhat_neopixel_test.py NEW

On Windows PowerShell, set them with $env:BLINKA_U2IF = 1 and
$env:PYTHONPATH = "<path>\\src". With more than one u2if board plugged in,
also set BLINKA_U2IF_SERIAL_NUMBER to the board's USB serial number.

Each run takes about 35 s on the new code and about 45 s on the old.

Phases and what to look for
---------------------------
1. Corners (3 s). Red at (0, 0), green at (7, 0), blue at (0, 7), white at
   (7, 7). Checks the wiring and the xy() mapping. Same on both versions.
2. Speed (8 s). One white dot chases through LEDs 0..63 as fast as Blinka
   can write. Prints frames per second and show() times. Measured on a
   64-LED HAT on macOS: old 9.5 frames/s (median 106.5 ms), new 155 frames/s
   (median 5.9 ms). On the new code, watch for doubled dots or stray LEDs.
3. Last frame after a burst (4 s hold). 60 red frames back to back, then one
   blue frame. The HAT must end all BLUE. If writes didn't wait for the latch
   time, frames would run together and the last one could be lost.
4. Checkerboard after a burst (4 s hold). 60 changing frames, then a green
   and off checkerboard that must be exact, with no leftover colors.
5. Pin change (9 s). Checks a driver bug: the old code sets up the NeoPixel
   pin on the first write only (an _neopixel_initialized flag that ignores
   the pin), so writes to any other pin come out on the first pin. All green
   on GP2, then all red written to GP3, then all blue on GP2 again.
     - New code (u2if-neopixel-timeouts, 2026-12-16): the HAT stays GREEN
       during 5b, then turns blue.
     - Old code (main at 0571572, behavior unchanged since 2021-04-24): the
       HAT turns RED during 5b, because the red frame meant for GP3 comes out
       on GP2.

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
N = 64  # LEDs on the Unicorn HAT
BRIGHTNESS = 0.15  # keeps the current draw low; full white is several amps
SPEED_SECONDS = 8  # how long phase 2 runs
BURST_FRAMES = 60  # frames written back to back in phases 3 and 4
HOLD_SECONDS = 4  # how long phases 3 and 4 hold their final frame


def say(text):
    """Print a line with the run's label and the time, without buffering."""
    print(f"[{LABEL} {time.strftime('%H:%M:%S')}] {text}", flush=True)


def xy(x, y):
    """LED index of grid position (x, y).

    The Unicorn HAT's LEDs zig-zag: even rows run right to left, odd rows
    left to right. Copied from blinka_u2if_picomate_unicornhat.py.
    """
    return y * 8 + (7 - x) if y % 2 == 0 else y * 8 + x


say(f"driver: {driver_module.__file__}")
pixels = neopixel.NeoPixel(board.GP2, N, brightness=BRIGHTNESS, auto_write=False)

# Phase 1: corners, to check wiring and orientation.
say("PHASE 1 (3 s): corners: red (0,0), green (7,0), blue (0,7), white (7,7)")
pixels.fill(0)
pixels[xy(0, 0)] = (255, 0, 0)
pixels[xy(7, 0)] = (0, 255, 0)
pixels[xy(0, 7)] = (0, 0, 255)
pixels[xy(7, 7)] = (255, 255, 255)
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
    "BLUE frame. HAT must end all BLUE"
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
for y in range(8):
    for x in range(8):
        pixels[xy(x, y)] = (0, 255, 0) if (x + y) % 2 == 0 else (0, 0, 0)
pixels.show()
time.sleep(HOLD_SECONDS)

# Phase 5: pin change. The u2if firmware drives one NeoPixel pin at a time.
# The new driver moves it to whichever pin a write is for; the old one kept
# the first pin, so the red frame for GP3 would light the HAT on GP2.
say("PHASE 5a (3 s): all GREEN on GP2")
pixels.fill((0, 255, 0))
pixels.show()
time.sleep(3)
say("PHASE 5b (3 s): all RED written to GP3 (nothing wired). HAT should STAY GREEN")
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
