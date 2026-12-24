#!/usr/bin/env bash
# Install firmware toolchain deps and prepare local config. Idempotent.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v arduino-cli >/dev/null || { echo "arduino-cli is required" >&2; exit 1; }
command -v go >/dev/null || { echo "go is required" >&2; exit 1; }
# Pinned so that a new upstream release cannot change what CI and releases build. An already installed core is kept.
ESP32_CORE=3.3.12
ESP8266_CORE=3.1.2
arduino-cli core update-index
arduino-cli core list | grep -q '^esp32:esp32 ' || arduino-cli core install "esp32:esp32@$ESP32_CORE"
ESP8266_INDEX=https://arduino.esp8266.com/stable/package_esp8266com_index.json
arduino-cli core update-index --additional-urls "$ESP8266_INDEX"
arduino-cli core list | grep -q '^esp8266:esp8266 ' || arduino-cli core install "esp8266:esp8266@$ESP8266_CORE" --additional-urls "$ESP8266_INDEX"
arduino-cli lib install "LovyanGFX@1.3.2" "ArduinoJson@7.4.3" "TJpg_Decoder@1.1.0" "U8g2@2.36.19"
if [ ! -f firmware/jf_flight_display/secrets.h ]; then
  cp firmware/jf_flight_display/secrets.h.example firmware/jf_flight_display/secrets.h
  echo "created firmware/jf_flight_display/secrets.h from the example - edit it before flashing"
fi
(cd service && go mod download)
