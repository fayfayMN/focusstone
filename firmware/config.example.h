// FocusStone device config — COPY to config.h and fill in.
// config.h is git-ignored so your Wi-Fi credentials never get committed.
// The device only ever knows the LOCAL Hermes URL — never a cloud API key.

#ifndef FOCUSSTONE_CONFIG_H
#define FOCUSSTONE_CONFIG_H

// --- Wi-Fi ---
#define WIFI_SSID       "your-network"
#define WIFI_PASSWORD   "your-password"

// --- Hermes gateway (your PC's LAN IP + port) ---
// Find your PC's IP with `ipconfig` (Windows). Must be reachable from the ESP32.
#define HERMES_BASE_URL "http://192.168.1.50:8787"
#define DEVICE_ID       "focusstone-1"

// --- Timer durations (seconds) ---
// These are the on-device defaults; the device can also pull /config at boot.
#define WORK_S          (25 * 60)
#define BREAK_S         (5  * 60)
#define LONG_BREAK_S    (15 * 60)
#define LONG_BREAK_EVERY 4        // every Nth break is a long break

// --- Hardware pins ---
#define BUTTON_PIN      0         // built-in BOOT button on many ESP32 devkits
#define LONG_PRESS_MS   1000      // hold this long to reset the session

// --- OLED (SSD1306 128x64 over I2C) ---
#define OLED_SDA        21
#define OLED_SCL        22
#define OLED_ADDR       0x3C

#endif  // FOCUSSTONE_CONFIG_H
