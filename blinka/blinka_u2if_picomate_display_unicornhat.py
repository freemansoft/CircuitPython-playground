# SPDX-FileCopyrightText: 2026 Joe Freeman
#
# SPDX-License-Identifier: MIT
"""Alternate updates between an SH1106 SPI OLED and a Pimoroni Unicorn HAT on
a Raspberry Pi Pico running u2if firmware, mounted on a DeskPi PicoMate.

Each round draws one Unicorn HAT frame, then one display frame showing the
round number and how long each update took. The two use different u2if paths:

    Unicorn HAT  NeoPixel data over the USB serial (CDC) port, on GP2
    SH1106       SPI1 over USB HID; each write is a 128-byte page or a few
                 command bytes, under the 192-byte size that would be
                 streamed over serial

Note that the SH1106 packet write size is sized for HID so this demo never
actually leverages the CDC streaming.

Wiring (same as blinka_u2if_picomate_unicornhat.py and the deskpi-picomate
spi_sh1106_oled_display.py):

    Unicorn HAT data (Pi pin 12)  -> GP2, PicoMate connector 2
    Unicorn HAT 5V / GND          -> separate 5V supply, GND joined to PicoMate
    SH1106 SCK / DIN              -> GP10 / GP11 (SPI1)
    SH1106 CS / DC / RES          -> GP13 / GP1 / GP0

It runs a fixed number of rounds (--rounds, default 100), then turns the LEDs
off and clears the display. Ctrl+C does the same cleanup.

Requires: pip install adafruit-circuitpython-neopixel adafruit-circuitpython-framebuf
          adafruit-circuitpython-busdevice, and font5x8.bin next to this script,
          in lib/, or one folder up.
Blinka uses u2if only when BLINKA_U2IF is set; in PowerShell: $env:BLINKA_U2IF = 1
"""

import argparse
import math
import os
import time

import adafruit_framebuf
import board
import busio
import digitalio
import neopixel
from adafruit_bus_device import spi_device

# pylint: disable=no-member  # GPxx pins exist only on the Pico / U2IF board module

# Unicorn HAT
PIXEL_PIN = board.GP2
GRID = 8
BRIGHTNESS = 0.15

# SH1106 on SPI1
WIDTH = 128
HEIGHT = 64
SPI_CLOCK_PIN = board.GP10
SPI_MOSI_PIN = board.GP11
SPI_MISO_PIN = board.GP12
CS_PIN = board.GP13
DC_PIN = board.GP1
RESET_PIN = board.GP0
ROW_OFFSET = 0
COL_OFFSET = 2


# pylint: disable=invalid-name,abstract-method
class SH1106_SPI(adafruit_framebuf.FrameBuffer):
    """Minimal SH1106 SPI driver built on adafruit_framebuf.

    The same driver as deskpi-picomate's spi_sh1106_oled_display.py.
    """

    def __init__(  # pylint: disable=too-many-arguments
        self,
        width,
        height,
        spi,
        dc,
        cs,
        reset=None,
        *,
        baudrate=4000000,
        col_offset=2,
        row_offset=0,
    ):
        self.pages = height // 8
        self.col_offset = col_offset
        self.row_offset = row_offset
        self.buffer = bytearray(self.pages * width)
        super().__init__(
            self.buffer, width, height, buf_format=adafruit_framebuf.MVLSB
        )
        self.dc = dc
        self.dc.switch_to_output(value=False)
        self.reset = reset
        self.spi_device = spi_device.SPIDevice(
            spi, cs, baudrate=baudrate, polarity=0, phase=0
        )
        if self.reset:
            self.reset.switch_to_output(value=True)
            time.sleep(0.001)
            self.reset.value = False
            time.sleep(0.01)
            self.reset.value = True
            time.sleep(0.01)
        self.init_display()

    def write_cmd(self, *cmds):
        """Send one or more command bytes in a single SPI transaction"""
        self.dc.value = False
        with self.spi_device as spi:
            spi.write(bytes(cmds))

    def write_data(self, buf):
        """Send display RAM data"""
        self.dc.value = True
        with self.spi_device as spi:
            spi.write(buf)

    def init_display(self):
        """SH1106 power up sequence"""
        self.write_cmd(0xE3)
        self.write_cmd(0xE3)
        self.write_cmd(
            0xAE,  # display off
            0xD5,
            0x80,  # clock divide / oscillator
            0xA8,
            self.height - 1,  # multiplex ratio
            0xD3,
            0x00,  # display offset
            0x40 | (self.row_offset & 0x3F),  # start line
            0xAD,
            0x8B,  # DC-DC converter on
            0xA1,  # segment remap
            0xC8,  # COM scan direction
            0xDA,
            0x12,  # COM pins hardware config
            0x81,
            0x80,  # contrast
            0xD9,
            0x22,  # precharge period
            0xDB,
            0x35,  # VCOM deselect level
            0xA4,  # display follows RAM
            0xA6,  # normal - not inverted
        )
        self.fill(0)
        self.show()
        self.write_cmd(0xAF)  # display on

    def show(self):
        """Push the framebuffer to the display one page (8 rows) at a time"""
        col = self.col_offset
        for page in range(self.pages):
            self.write_cmd(0xB0 | page, 0x00 | (col & 0x0F), 0x10 | (col >> 4))
            start = page * self.width
            self.write_data(self.buffer[start : start + self.width])


def find_font(name="font5x8.bin"):
    """Find the framebuf font next to this script, in lib/, or one folder up."""
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (
        os.getcwd(),
        here,
        os.path.join(here, "lib"),
        os.path.dirname(here),
    ):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    raise OSError(
        f"Can't find {name} - copy it next to this program or into lib/"
    )


def xy(x, y):
    """Map (x, y) to the Unicorn HAT's zig-zag LED index."""
    if y % 2 == 0:
        return y * GRID + (GRID - 1 - x)
    return y * GRID + x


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


def draw_plasma(pixels, frame):
    """Fill the HAT with one frame of a moving plasma pattern."""
    t = frame * 0.3
    for y in range(GRID):
        for x in range(GRID):
            v = (
                math.sin(x * 0.6 + t)
                + math.sin(y * 0.6 - t)
                + math.sin((x + y) * 0.4 + t)
            )
            pixels[xy(x, y)] = wheel((v + 3) * 42)


def draw_status(display, font, frame, rounds, hat_ms, oled_ms):
    """Draw the round number, last update times and a progress bar."""
    display.fill(0)
    display.rect(0, 0, WIDTH, HEIGHT, 1)
    display.text(" u2if HAT + OLED", 0, 4, 1, font_name=font)
    display.text(f" round {frame + 1}/{rounds}", 0, 18, 1, font_name=font)
    display.text(f" HAT  {hat_ms:6.1f} ms", 0, 30, 1, font_name=font)
    display.text(f" OLED {oled_ms:6.1f} ms", 0, 40, 1, font_name=font)
    bar = int((WIDTH - 8) * (frame + 1) / rounds)
    display.rect(4, HEIGHT - 10, WIDTH - 8, 6, 1)
    display.rect(4, HEIGHT - 10, bar, 6, 1, fill=True)


def force_streaming(threshold):
    """Test only: lower Blinka's u2if streaming threshold and count streamed writes.

    Each 128-byte SH1106 page is normally sent over HID. With a threshold
    below 128 the page data goes through the streamed (serial) path instead,
    so the real display receives streamed writes in between NeoPixel frames.
    This changes a private Blinka setting and needs the u2if SPI streaming
    change. Returns a dict of counts, or None when threshold is None.
    """
    if threshold is None:
        return None
    # pylint: disable=import-outside-toplevel,protected-access
    from adafruit_blinka.microcontroller.rp2040_u2if.rp2040_u2if import (
        RP2040_u2if,
    )

    if not hasattr(RP2040_u2if, "_stream_write"):
        raise SystemExit("This Blinka has no u2if SPI streaming.")
    RP2040_u2if.STREAM_THRESHOLD = threshold
    counts = {"streamed": 0, "ok": 0, "hid_fallback": 0, "failed": 0}
    original = RP2040_u2if._stream_write

    def counted(self, cmd_id, header, payload, timeout):
        result = original(self, cmd_id, header, payload, timeout)
        counts["streamed"] += 1
        key = {True: "ok", None: "hid_fallback", False: "failed"}[result]
        counts[key] += 1
        return result

    RP2040_u2if._stream_write = counted
    print(f"streaming SPI writes over {threshold} bytes (test only)")
    return counts


def main():
    """Alternate HAT and display updates, then clean up."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--rounds", type=int, default=100, help="rounds to run"
    )
    parser.add_argument(
        "--stream-threshold",
        type=int,
        default=None,
        help="test only: stream SPI writes larger than this many bytes "
        "(e.g. 64, so each 128-byte display page is streamed)",
    )
    args = parser.parse_args()
    rounds = args.rounds
    font = find_font()
    streamed = force_streaming(args.stream_threshold)

    pixels = neopixel.NeoPixel(
        PIXEL_PIN, GRID * GRID, brightness=BRIGHTNESS, auto_write=False
    )

    # Drive CS high (deselected) before SPI starts so the display ignores
    # noise from the SPI pin setup.
    cs_io = digitalio.DigitalInOut(CS_PIN)
    cs_io.switch_to_output(value=True)
    dc_io = digitalio.DigitalInOut(DC_PIN)
    dc_io.switch_to_output(value=False)
    spi1 = busio.SPI(clock=SPI_CLOCK_PIN, MOSI=SPI_MOSI_PIN, MISO=SPI_MISO_PIN)
    reset_io = digitalio.DigitalInOut(RESET_PIN)
    display = SH1106_SPI(
        WIDTH,
        HEIGHT,
        spi1,
        dc_io,
        cs_io,
        reset_io,
        col_offset=COL_OFFSET,
        row_offset=ROW_OFFSET,
    )

    hat_times = []
    oled_times = []
    hat_ms = oled_ms = 0.0
    try:
        for frame in range(rounds):
            draw_plasma(pixels, frame)
            start = time.perf_counter()
            pixels.show()
            hat_ms = (time.perf_counter() - start) * 1000
            hat_times.append(hat_ms)

            draw_status(display, font, frame, rounds, hat_ms, oled_ms)
            start = time.perf_counter()
            display.show()
            oled_ms = (time.perf_counter() - start) * 1000
            oled_times.append(oled_ms)
    except KeyboardInterrupt:
        pass
    finally:
        pixels.fill((0, 0, 0))
        pixels.show()
        display.fill(0)
        display.show()
        pixels.deinit()
        spi1.deinit()

    if hat_times:
        done = len(hat_times)
        print(f"rounds completed: {done}")
        print(
            f"Unicorn HAT update: avg {sum(hat_times) / done:.1f} ms, "
            f"max {max(hat_times):.1f} ms"
        )
        print(
            f"SH1106 update:      avg {sum(oled_times) / done:.1f} ms, "
            f"max {max(oled_times):.1f} ms"
        )
    if streamed is not None:
        # NeoPixel writes also use the serial port but not _stream_write,
        # so these counts are SPI writes only.
        print(f"streamed SPI writes: {streamed}")
    print("LEDs off, display cleared")


if __name__ == "__main__":
    main()
