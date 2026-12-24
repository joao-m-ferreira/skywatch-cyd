# Emulator tests

`tests/sim/` boots the firmware in [esp32sim](https://github.com/mikroverk/esp32sim) (v0.5.0), from
the classic ESP32 mask ROM onwards, and checks what it prints and draws. No board is needed.

## Run

```sh
BOARDS="cyd ttgo-tdisplay" VERSION=0.0.0-sim scripts/package.sh   # needs arduino-cli, see scripts/setup.sh
python3 -m unittest discover -s tests/sim -p 'check_*.py' -v
```

`SIM_IMAGE_DIR` points the tests at another folder of `*-merged.bin` files, for example the
downloaded files of a release. The emulator (macOS arm64 or Linux x86_64) and Espressif's mask ROM
are downloaded once into `tests/sim/.cache`, pinned by SHA-256. Console logs and screen captures
are written to `tests/sim/out/`. The `sim` workflow does the same on every pull request.

The older `scripts/emu-smoke.sh` is separate: it reaches the real flight-data services.

## What is checked

- CYD: first boot opens WiFi setup mode, without a crash or reset, and draws the setup screen.
- CYD: `set ssid` / `set pass` over serial join a virtual WPA2 network; `show` does not print the
  password. Outside traffic is refused, so the fetch must fail cleanly and the firmware keep running.
- TTGO T-Display: first boot reaches setup mode and draws something.

## What is not checked

- Real flight data, TLS against the real services, routes and photos (no internet in these tests).
- How the screen looks to a person: the capture is only checked for having content. The emulator
  does not model the backlight, the RGB LED or the light sensor.
- Touch, the web page and MCP server, night mode.
- Real radio and WiFi range, power, and the other boards in `firmware/boards.json`. The emulator
  cannot run ESP8266 builds.
