"""Boot the firmware built from this checkout in esp32sim and check what it prints and draws.

Hermetic apart from the pinned downloads: the Wi-Fi network is virtual (made-up name and
password) and --net none refuses all traffic to the outside.
"""

import os
import unittest
from pathlib import Path

import simlib

IMAGES = Path(os.environ.get("SIM_IMAGE_DIR") or simlib.ROOT / "dist")
CRASHES = ("Guru Meditation", "abort() was called", "Backtrace:")


def image(board):
    found = sorted(IMAGES.glob(f"skywatch-cyd-*-{board}-merged.bin"))
    if len(found) != 1:
        raise FileNotFoundError(f"expected one merged image for {board} in {IMAGES}: {found}")
    return found[0]


def boot(name, board, *args, seconds=20):
    return simlib.run(
        name, "esp32", "--board", board, "--flash-image", image(board), "--flash-mb", "4",
        "--console", "uart0", *args, seconds=seconds,
    )


class SimCase(unittest.TestCase):
    def assert_healthy(self, log):
        for text in CRASHES:
            self.assertNotIn(text, log)
        self.assertEqual(log.count("rst:0x"), 1, "the board reset during the run")


class Cyd(SimCase):
    @classmethod
    def setUpClass(cls):
        cls.png = simlib.OUT / "cyd-setup.png"
        cls.png.unlink(missing_ok=True)
        cls.log = boot("cyd-setup", "cyd", "--tft-png", cls.png)

    def test_first_boot_opens_setup_mode(self):
        self.assertIn(": type 'help' for settings", self.log)
        self.assertIn("reset reason: power on, crashes in a row: 0", self.log)
        self.assertRegex(
            self.log, r"setup mode \(no WiFi saved yet\): join WiFi 'skywatch-\w{4}'"
        )
        self.assert_healthy(self.log)

    def test_setup_screen_is_drawn(self):
        width, height, pixels = simlib.png_pixels(self.png)
        self.assertEqual((width, height), (320, 240))
        white = sum(1 for p in pixels if min(p) > 200)
        black = sum(1 for p in pixels if max(p) < 40)
        # The QR code, the text and the background all have to be there.
        self.assertGreater(white, 3000)
        self.assertGreater(black, 3000)
        self.assertGreater(len(set(pixels)), 3)

    def test_serial_settings_join_a_network(self):
        log = boot(
            "cyd-wifi", "cyd",
            "--wifi", "ssid=sim-net,psk=sim-password", "--net", "none",
            "--inject", "set ssid sim-net\n", "--inject-on", "then open http://",
            "--inject", "set pass sim-password\n", "--inject-on", "ok, saved (ssid)",
            "--inject", "show\n", "--inject-on", "setup mode: connected",
            seconds=60,
        )
        self.assertIn("setup mode: connected, the setup WiFi is closed", log)
        self.assertIn("ssid     sim-net", log)
        self.assertIn("pass     ****", log)
        # With all outside traffic refused, fetching must fail cleanly and keep running.
        self.assertIn("fetch failed; keeping last data", log)
        self.assertNotIn("sim-password", simlib.firmware_output(log), "the Wi-Fi password was echoed on the console")
        self.assert_healthy(log)


class TDisplay(SimCase):
    def test_boots_and_draws(self):
        png = simlib.OUT / "tdisplay-setup.png"
        png.unlink(missing_ok=True)
        log = boot("tdisplay-setup", "ttgo-tdisplay", "--tft-png", png)
        self.assertIn("setup mode (no WiFi saved yet)", log)
        self.assert_healthy(log)
        _, _, pixels = simlib.png_pixels(png)
        self.assertGreater(len(set(pixels)), 1, "the screen is one flat colour")


if __name__ == "__main__":
    unittest.main()
