# SPDX-FileCopyrightText: 2022 Joe Freeman joe@freemansoft.com
#
# SPDX-License-Identifier: MIT
#
"""
Libraries needed that must be copied to /lib
    adafruit_pcd8544.mpy
    adafruit_framebuf.mpy
Fonts that must be copied to the root or the same directory as the script
    font5x8.bin must be acquired from from https://github.com/adafruit/Adafruit_CircuitPython_framebuf/blob/main/examples/font5x8.bin
WiFi - this script never calls wifi.radio.connect(). CircuitPython auto-connects
at boot from settings.toml on the board:
    CIRCUITPY_WIFI_SSID = "your-network"
    CIRCUITPY_WIFI_PASSWORD = "your-password"
    CIRCUITPY_WEB_API_PASSWORD = "pick-a-password"
                (opt - enables code.circuitpython.org web editor)
settings.toml holds secrets - it is gitignored and never committed.
ESP32-class chips only see 2.4 GHz networks.
See below for pin assignments
"""

import ipaddress
import time

import adafruit_pcd8544
import board
import busio
import digitalio
import wifi

print("Hello World!")


#  TODO do font size math to make this work on other displays
def display_ip_compressed(
    display, our_address, text_row, char_width=6, char_height=10
):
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


def display_text(
    display, text, text_row, text_col, char_height=10, char_width=6
):
    y_position = char_height * text_row
    display.text(text, char_width * text_col, y_position, 1)


#################################################################
# Wiring - Seeed Studio XIAO ESP32C3 (CircuitPython board: seeed_xiao_esp32c3)
# Nokia 5110 (PCD8544) to XIAO
#   CLK -> D8  = GPIO8  = hardware SPI SCK  = board.SCK
#   DIN -> D10 = GPIO10 = hardware SPI MOSI = board.MOSI
#   DC  -> D6  = GPIO21
#   CE  -> D5  = GPIO7
#   RST -> D4  = GPIO6  (not D9: D9 is the BOOT button / strapping pin)
#   VCC -> 3V3 (3.3V, not 5V)   GND -> GND
#   Backlight (optional): 3V3 through a ~47R resistor, or not connected
# Strapping pins: GPIO2 (D0), GPIO8 (D8), GPIO9 (D9)
# The XIAO has no user LED: the D0 blink below is a no-op (D0 = GPIO2)
#################################################################


def demo_esp32c3():
    DISPLAY_LED = board.D0  # no LED on XIAO D0 - blink is a no-op
    DISPLAY_CE = board.D5  # chip select
    DISPLAY_DC = board.D6  # data/command
    DISPLAY_RST = board.D4  # reset - D9 is BOOT/strapping on the XIAO

    #################################################################

    # Show we're up using status light on D0 (no-op on the XIAO - no LED there)
    try:
        led = digitalio.DigitalInOut(DISPLAY_LED)
        led.direction = digitalio.Direction.OUTPUT
        led.value = 0
        for _ in range(1, 4):
            led.value = not led.value
            time.sleep(0.1)
            led.value = not led.value
            time.sleep(0.1)
    except AttributeError:
        # some environments don't expose the onboard LED
        pass

    print("Available WiFi networks:")
    for network in wifi.radio.start_scanning_networks():
        print(
            "\t%s\t\tRSSI: %d\tChannel: %d"
            % (str(network.ssid, "utf-8"), network.rssi, network.channel)
        )
    wifi.radio.stop_scanning_networks()

    # LCD setup - SPI uses board.SCK (D8) and board.MOSI (D10)
    spi = busio.SPI(board.SCK, MOSI=board.MOSI)
    dc = digitalio.DigitalInOut(DISPLAY_DC)
    cs = digitalio.DigitalInOut(DISPLAY_CE)
    reset = digitalio.DigitalInOut(DISPLAY_RST)
    display = adafruit_pcd8544.PCD8544(spi, dc, cs, reset)
    display.contrast = 40  # 0-127, higher=darker; 40 tuned for this XIAO ESP32C3 + 5110 module (varies by module/temperature)
    display.fill(0)
    display.show()

    # compress the width needed by putting a blank space instead of "."
    display_text(display, "IP Address", 0, 0)
    # can be too wide for screen
    our_address = wifi.radio.ipv4_address
    print("IP Address: %s" % our_address)
    display_ip_compressed(display, our_address, 1)
    display.show()


demo_esp32c3()

ipv4 = ipaddress.ip_address("8.8.4.4")

while True:
    time.sleep(30)
    print("Ping google.com: %f ms" % (wifi.radio.ping(ipv4) * 1000))
