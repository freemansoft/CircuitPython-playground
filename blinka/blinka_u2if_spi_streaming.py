# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Time SPI writes on an RP2040 running u2if firmware.

Blinka's u2if SPI writes go over USB HID in 61-byte pieces, one round trip
each. With the u2if SPI streaming change, a write larger than 192 bytes is
announced over HID and its data is sent over the board's USB serial (CDC)
port instead. This script times writes of several sizes at several SPI clocks
so you can see the difference.

Wiring: nothing is required; the data is clocked out on SCK and MOSI whether
or not anything is attached. On a Pico that is GP18 (SCK) and GP19 (MOSI).
Put a logic analyzer or scope on those pins if you want to watch the bus.

Run it twice to compare:
    python blinka_u2if_spi_streaming.py           # streamed where possible
    python blinka_u2if_spi_streaming.py --hid     # every write over HID

--hid switches off the serial path by setting a private flag of Blinka's
u2if helper. That only works with the streaming change installed; without it
every write uses HID anyway, and the script says so.

Blinka uses u2if only when BLINKA_U2IF is set; in PowerShell: $env:BLINKA_U2IF = 1
Set BLINKA_U2IF_SERIAL_NUMBER if more than one u2if board is plugged in.
"""

import argparse
import time

import board
import busio
from adafruit_blinka.microcontroller.rp2040_u2if.rp2040_u2if import rp2040_u2if

# Writes above this size are streamed; at or below it they always use HID.
# This exists to test multiple CDC streams in
# the streaming code in https://github.com/adafruit/Adafruit_Blinka/pull/1167
STREAM_THRESHOLD = getattr(rp2040_u2if, "STREAM_THRESHOLD", None)

SIZES = [64, 192, 193, 1024, 4096, 16384, 65536]
BAUDRATES = [1_000_000, 4_000_000, 12_000_000]


def parse_args():
    """Read the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--hid", action="store_true", help="send every write over HID"
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=3,
        help="writes per size; the fastest is reported (default 3)",
    )
    parser.add_argument(
        "--max-size",
        type=int,
        default=max(SIZES),
        help="skip sizes above this many bytes (default %(default)s)",
    )
    return parser.parse_args()


def force_hid():
    """Make the u2if helper send large writes over HID. Returns True if it could."""
    if STREAM_THRESHOLD is None or not hasattr(
        rp2040_u2if, "_serial_unavailable"
    ):
        return False
    # pylint: disable=protected-access
    if rp2040_u2if._serial is not None:
        rp2040_u2if._serial.close()
        rp2040_u2if._serial = None
    rp2040_u2if._serial_unavailable = True
    return True


def path_for(size, hid_only):
    """Name the USB path a write of this size takes."""
    if hid_only or STREAM_THRESHOLD is None or size <= STREAM_THRESHOLD:
        return "HID"
    return "serial"


def time_write(spi, data, repeats):
    """Return the fastest of several timed writes, in seconds."""
    best = None
    for _ in range(repeats):
        start = time.perf_counter()
        spi.write(data)
        elapsed = time.perf_counter() - start
        best = elapsed if best is None else min(best, elapsed)
    return best


def main():
    """Time each size at each clock and print a table."""
    args = parse_args()

    hid_only = False
    if args.hid:
        hid_only = force_hid()
        if not hid_only:
            print(
                "This Blinka has no SPI streaming; every write uses HID already."
            )
    elif STREAM_THRESHOLD is None:
        print("This Blinka has no SPI streaming; every write uses HID.")
        hid_only = True

    sizes = [size for size in SIZES if size <= args.max_size]

    spi = busio.SPI(board.SCK, MOSI=board.MOSI)
    while not spi.try_lock():
        pass

    try:
        print(
            f"{'clock':>8} {'bytes':>7} {'path':>6} {'time ms':>9} "
            f"{'KB/s':>8} {'bus %':>6}"
        )
        for baudrate in BAUDRATES:
            spi.configure(baudrate=baudrate)
            # The first write after configuring opens ports; keep it out of
            # the timings.
            spi.write(bytes(max(sizes)))
            for size in sizes:
                data = bytes((i * 7) & 0xFF for i in range(size))
                elapsed = time_write(spi, data, args.repeats)
                rate = size / elapsed / 1024
                # Share of the requested clock rate actually achieved.
                bus = 100 * size * 8 / baudrate / elapsed
                print(
                    f"{baudrate / 1e6:>6g}MHz {size:>7} "
                    f"{path_for(size, hid_only):>6} {elapsed * 1000:>9.1f} "
                    f"{rate:>8.1f} {bus:>5.0f}%"
                )
            print()
    finally:
        spi.unlock()
        spi.deinit()

    print(
        "bus % compares against the requested clock; the RP2040 may run SPI "
        "somewhat slower than requested, so treat it as approximate."
    )


if __name__ == "__main__":
    main()
