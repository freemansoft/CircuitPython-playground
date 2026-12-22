# SPDX-FileCopyrightText: 2022 Joe Freeman joe@freemansoft.com
#
# SPDX-License-Identifier: MIT
#
"""
Libraries needed that must be copied to /lib
    adafruit_pcd8544.mpy
    adafruit_framebuf.mpy
For Blinka Installs
    pip3 install adafruit-blinka
    pip3 install adafruit-circuitpython-framebuf
    pip3 install adafruit-circuitpython-pcd8544
Fonts that must be copied to the root or the same directory as the script
    font5x8.bin must be acquired from from https://github.com/adafruit/Adafruit_CircuitPython_framebuf/blob/main/examples/font5x8.bin
See below for pin assignments

import pcd8544_5110_ip_address_demo_pico
from pcd8544_5110_ip_address_demo_pico import *
demo_pico()
"""

# test program without the network portion
import adafruit_pcd8544

import board
import busio
import digitalio
import time

#  TODO do font size math to make this work on other displays
def display_ip_compressed(display, our_address, text_row, char_width=6, char_height=10):
    """
    5x8 - font
    6x10 - pad one on the side and two on the bottom
    5 lines of text is 50 pixels or 48 vertical pixels because we don't need to pad the last row
    writes out an IP address replacing the 6 pixels wide '.' character
    with a 4 pixels wide zone holding a 2x2 square dot
    each octet is placed after the previous one using its actual digit count,
    so short octets (e.g. 192.168.0.239) flow from the left instead of leaving gaps
    Nokia display is 84x48 = 14 characters wide = 84 pixels
    worst case is 4 octets of 3 digits: 12*6 + 3*4 = 84 pixels
    Each character is 6 (5+1) wide.  Each character is 10 (8+2) tall
    """
    y_position = char_height * text_row
    display.text("              ", 0, y_position, 1)  # erase the line
    if our_address:
        our_octets = str(our_address).split(".")
        x_position = 0
        for i, octet in enumerate(our_octets):
            display.text(octet, x_position, y_position, 1)
            x_position += len(octet) * char_width
            if i < len(our_octets) - 1:
                display.rect(
                    x_position + 1, y_position + (char_height - 5), 2, 2, 1
                )
                x_position += 4
    display.show()


def display_text(display, text, text_row, text_col, char_height=10, char_width=6):
    y_position = char_height * text_row
    display.text(text, char_width * text_col, y_position, 1)


#################################################################
# Pico Pins - SPI0
# GP20 -              = RESET
# GP19 - SPI0 TX MOSI = D IN
# GP18 - SPI0 SCK     = CLK
# GP17 - SPI0 CSn     = CE
# GP16 - SPI0 RX      = DC
# Backlight not connected


def demo_pico():
    DISPLAY_RESET = board.GP20  # pin26
    DISPLAY_DC = board.GP16  # pin 21
    DISPLAY_CS = board.GP17  # pin 22
    SCK = board.GP18  # pin 24
    MOSI = board.GP19  # pin 25

    #################################################################

    # Show we're up using status light on LED
    try:
        led = digitalio.DigitalInOut(board.LED)
        led.direction = digitalio.Direction.OUTPUT
        led.value = 0
        for _ in range(1, 4):
            led.value = not led.value
            time.sleep(0.1)
            led.value = not led.value
            time.sleep(0.1)
    except AttributeError:
        # u2if uses the onboard LED for its own status purposes
        pass  # u2if doesnt' support the led

    # LCD setup
    spi = busio.SPI(SCK, MOSI=MOSI)
    dc = digitalio.DigitalInOut(DISPLAY_DC)  # data/command
    cs = digitalio.DigitalInOut(DISPLAY_CS)  # Chip select
    reset = digitalio.DigitalInOut(DISPLAY_RESET)  # reset
    display = adafruit_pcd8544.PCD8544(spi, dc, cs, reset)
    display.contrast = 60
    display.fill(0)
    display.show()

    # compress the width needed by putting a blank space instead of "."
    our_address = "192.168.100.109"
    print("IP Address: %s" % our_address)
    display_text(display, "IP Address", 0, 0)
    display_ip_compressed(display, our_address, 1)
    display_text(display, str(our_address), 2, 0)
    display_text(display, "==========", 3, 2)
    display.show()


print("Starting Display Test")
demo_pico()
print("Completed Display Test")
