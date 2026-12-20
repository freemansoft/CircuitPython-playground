# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Time HID round trips and streamed SPI writes on a u2if board, to compare
boards, u2if firmware builds or copies of Blinka.

What it measures
----------------
HID round trip: 500 digitalio reads of GP3. Each read is one USB HID request
and reply, so this is the cost of any small Blinka call. Expect about 2.1 ms
on any u2if board: the computer polls the board every 1 ms, and the request
and its reply land in different 1 ms frames.

SPI writes: busio.SPI.write() on SPI0 (SCK GP18, MOSI GP19 on a Pico) at
24 MHz, at 192, 1,024, 8,000 and 115,200 bytes, median of 3 after a warm-up
write. These are the sizes and method of the SPI table in the "Making Blinka
faster on a u2if Pico" article. Writes over 192 bytes go over the board's USB
serial (CDC) port. Each line also prints the time the bits take on the wire,
so the rest is USB and firmware time. 115,200 bytes is one 240x240 RGB565
display frame.

Wiring: nothing is required. GP3 is read as an input, and SPI data is clocked
out on SCK and MOSI whether or not anything is attached.

Running it
----------
Blinka uses u2if only when BLINKA_U2IF is set. PYTHONPATH picks which copy of
Blinka's src runs, ahead of any installed one; the first line printed shows
the driver file actually used. With more than one u2if board plugged in, set
BLINKA_U2IF_SERIAL_NUMBER to the board's USB serial number. The optional
argument labels the output.

    BLINKA_U2IF=1 BLINKA_U2IF_SERIAL_NUMBER=0x... \\
        PYTHONPATH=<Adafruit_Blinka>/src python -u blinka_u2if_hid_spi_benchmark.py PICO2

On Windows PowerShell, set them with $env:BLINKA_U2IF = 1,
$env:BLINKA_U2IF_SERIAL_NUMBER = "0x..." and $env:PYTHONPATH = "<path>\\src".

To compare two boards, run it three times on each, alternating boards, along
with blinka_u2if_picomate_unicornhat_neopixel_test.py for NeoPixel frame rates.

Results, Dec 2026: Blinka main, u2if built by CI from adafruit/u2if#32
(Pico SDK 2.2.0, GCC 10.2.1), three runs per board, each in a DeskPi PicoMate.

    Test                    Pico (RP2040)       Pico 2 (RP2350)
    HID round trip          2.17-2.27 ms        2.10-2.23 ms
    SPI write, 8,000 B      13.0-13.3 ms        13.0-13.7 ms
    SPI write, 115,200 B    154.8-158.9 ms      144.3-149.7 ms

Only the 115,200-byte write differs: it is limited by how fast the firmware
moves data through the serial port, and the Pico 2's faster CPU helps a little.
"""

import os
import statistics
import sys
import time

import board
import busio
import digitalio
from adafruit_blinka.microcontroller.rp2040_u2if import rp2040_u2if

LABEL = sys.argv[1] if len(sys.argv) > 1 else "u2if"
HID_READS = 500
SPI_SIZES = (192, 1_024, 8_000, 115_200)
SPI_REPEATS = 3
SPI_BAUD = 24_000_000

print(f"[{LABEL}] driver {rp2040_u2if.__file__}")
print(f"[{LABEL}] serial {os.environ.get('BLINKA_U2IF_SERIAL_NUMBER', '(not set)')}")

pin = digitalio.DigitalInOut(board.GP3)
pin.direction = digitalio.Direction.INPUT
_ = pin.value  # warm-up
start = time.perf_counter()
for _ in range(HID_READS):
    _ = pin.value
hid_ms = (time.perf_counter() - start) * 1000 / HID_READS
pin.deinit()
print(f"[{LABEL}] HID round trip: {hid_ms:.2f} ms ({HID_READS} reads)")

spi = busio.SPI(board.SCK, MOSI=board.MOSI)
while not spi.try_lock():
    pass
try:
    spi.configure(baudrate=SPI_BAUD)
    for size in SPI_SIZES:
        data = bytes(i & 0xFF for i in range(size))
        spi.write(data)  # warm-up
        times = []
        for _ in range(SPI_REPEATS):
            start = time.perf_counter()
            spi.write(data)
            times.append((time.perf_counter() - start) * 1000)
        wire_ms = size * 8 / SPI_BAUD * 1000
        print(
            f"[{LABEL}] SPI {size:>7,} B: median {statistics.median(times):7.1f} ms"
            f"  (runs {', '.join(f'{t:.1f}' for t in times)}; wire time {wire_ms:.1f} ms)"
        )
finally:
    spi.unlock()
    spi.deinit()
