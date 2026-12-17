# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Time raw MCP23017 output writes through Blinka, using the expander on an
Adafruit 16x2 RGB LCD + keypad backpack as a plain port expander.

Based on the MCP2221 + MCP23017 output test posted on the Adafruit forums:
https://forums.adafruit.com/viewtopic.php?p=826229#p826229
That test turns ten outputs on and off with 2 second pauses. This version drops
the pauses and times the writes, so two versions of Blinka can be compared.

What it measures
----------------
1. Per-pin writes, as in the forum test: ``pin.value = True/False`` through
   adafruit_mcp230xx. Each one reads the GPIO register, changes one bit and
   writes it back, so it is an I2C register read plus an I2C write.
2. Whole-port writes: ``mcp.gpio = value``, one I2C write that sets all 16
   pins. This shows how much of (1) is the library's read-modify-write.
On an MCP2221 it also counts the USB HID round trips (about 2 ms each), which
is where nearly all the time goes.

Pins
----
The backpack wires the MCP23017 like this (adafruit_character_lcd's
character_lcd_rgb_i2c.py):
  0-4   buttons (select, right, down, up, left) - inputs, never drive them
  6-8   backlight red, green, blue (low = on)
  9-12  LCD data D7, D6, D5, D4
  13    LCD enable - held low so the LCD ignores the data lines
  14    LCD read/write - held low; high would make the LCD drive the data lines
  15    LCD register select
This test toggles 6-12 and 15, so the backlight flashes. Run the LCD test
afterwards (or power-cycle) to put the display back in a known state.

Running it
----------
  pip3 install -r requirements.txt
  export BLINKA_MCP2221=1          # Powershell: $env:BLINKA_MCP2221=1
  python3 blinka/blinka_mcp2221_mcp23017_write_timing.py
To compare two Blinka checkouts, run it once with each on PYTHONPATH, e.g.
  PYTHONPATH=~/Documents/GitHub/freemansoft/Adafruit_Blinka/src python3 ...
"""

import argparse
import os
import statistics
import time

import board
import busio
import digitalio
from adafruit_mcp230xx.mcp23017 import MCP23017

TOGGLED = [6, 7, 8, 9, 10, 11, 12, 15]
HELD_LOW = [13, 14]  # LCD enable and read/write

parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
parser.add_argument("--passes", type=int, default=20, help="on/off passes to time")
parser.add_argument(
    "--pause", type=float, default=0, help="seconds between on and off (forum test: 2)"
)
parser.add_argument("--address", type=lambda s: int(s, 0), default=0x20)
args = parser.parse_args()


def count_round_trips():
    """Wrap the MCP2221's HID exchange so round trips can be counted, if present."""
    if not os.environ.get("BLINKA_MCP2221"):
        return None
    counter = [0]
    # pylint: disable=import-outside-toplevel,protected-access
    from adafruit_blinka.microcontroller.mcp2221.mcp2221 import mcp2221

    xfer = mcp2221._hid_xfer

    def counted(*a, **k):
        counter[0] += 1
        return xfer(*a, **k)

    mcp2221._hid_xfer = counted
    return counter


i2c = busio.I2C(board.SCL, board.SDA)
mcp = MCP23017(i2c, address=args.address)
trips = count_round_trips()

# MCP2221 GP0, as in the forum test: on while the test runs
led = None
if hasattr(board, "G0"):
    led = digitalio.DigitalInOut(board.G0)
    led.direction = digitalio.Direction.OUTPUT
    led.value = True

for n in HELD_LOW:
    pin = mcp.get_pin(n)
    pin.switch_to_output(value=False)
outputs = [mcp.get_pin(n) for n in TOGGLED]
for pin in outputs:
    pin.direction = digitalio.Direction.OUTPUT


def timed(action, writes):
    """Run action once; return (seconds per write, round trips per write)."""
    before = trips[0] if trips else 0
    start = time.perf_counter()
    action()
    elapsed = time.perf_counter() - start
    rts = (trips[0] - before) / writes if trips else None
    return elapsed / writes, rts


def set_each(value):
    for pin in outputs:
        pin.value = value


mask = sum(1 << n for n in TOGGLED)
held = mcp.gpio & ~mask & ~sum(1 << n for n in HELD_LOW)

print(f"MCP23017 at {args.address:#x}, toggling pins {TOGGLED}, {args.passes} passes")
per_pin, per_pin_rt, port, port_rt = [], [], [], []
total_start = time.perf_counter()
for _ in range(args.passes):
    for value in (True, False):
        t, r = timed(lambda v=value: set_each(v), len(outputs))
        per_pin.append(t)
        per_pin_rt.append(r)
        if args.pause:
            time.sleep(args.pause)
for _ in range(args.passes):
    for value in (mask, 0):
        t, r = timed(lambda v=value: setattr(mcp, "gpio", held | v), 1)
        port.append(t)
        port_rt.append(r)
total = time.perf_counter() - total_start


def report(label, times, rts):
    line = f"{label}: median {statistics.median(times) * 1000:.2f} ms"
    line += f", {1 / statistics.median(times):.0f} writes/s"
    if rts[0] is not None:
        line += f", {statistics.median(rts):.1f} USB round trips each"
    print(line)


report("per-pin write (pin.value)", per_pin, per_pin_rt)
report("whole-port write (mcp.gpio)", port, port_rt)
print(f"total: {total:.2f} s")

for pin in outputs:
    pin.value = False
if led:
    led.value = False
