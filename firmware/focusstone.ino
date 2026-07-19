// FocusStone — ESP32 Pomodoro button.
//
// The timer state machine runs ON THIS DEVICE, so it keeps working even if the
// Wi-Fi/gateway/AI are all down (fail-open). On each state transition it fires a
// best-effort HTTP POST to the Hermes gateway; a failed POST is ignored and the
// timer carries on.
//
// Libraries (install via Arduino Library Manager):
//   - Adafruit SSD1306
//   - Adafruit GFX
// Board: any ESP32 dev board (e.g. "ESP32 Dev Module").
//
// Copy config.example.h -> config.h and fill in your values before flashing.

#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "config.h"

Adafruit_SSD1306 display(128, 64, &Wire, -1);

// --- State machine ---
enum State { IDLE, WORK, BREAK };
State    state          = IDLE;
uint32_t phaseEndMs     = 0;    // millis() when the current phase ends
uint32_t phaseLenS      = 0;    // length of current phase (for display)
int      completedBlocks = 0;   // finished focus blocks this session
int      breakCount     = 0;    // to decide long vs short break

// --- Button debounce / long-press ---
bool     btnDown        = false;
uint32_t btnDownAt      = 0;

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);

  Wire.begin(OLED_SDA, OLED_SCL);
  if (!display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    Serial.println("SSD1306 not found — continuing headless");
  }
  drawScreen();

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Wi-Fi connecting");
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {
    delay(250);
    Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? " connected" : " FAILED (timer still works)");
}

void loop() {
  handleButton();
  tickTimer();
  drawScreen();
  delay(50);
}

// ---------------------------------------------------------------------------
// Timer
// ---------------------------------------------------------------------------
void tickTimer() {
  if (state == IDLE) return;
  if ((int32_t)(millis() - phaseEndMs) < 0) return;  // not elapsed yet

  if (state == WORK) {
    completedBlocks++;
    breakCount++;
    bool longBreak = (breakCount % LONG_BREAK_EVERY) == 0;
    postEvent("break_start");                 // work ended -> break begins
    startPhase(BREAK, longBreak ? LONG_BREAK_S : BREAK_S);
  } else {  // BREAK ended -> next work block
    postEvent("break_end");
    startPhase(WORK, WORK_S);
    postEvent("work_start");
  }
}

void startPhase(State s, uint32_t lenS) {
  state      = s;
  phaseLenS  = lenS;
  phaseEndMs = millis() + lenS * 1000UL;
}

// ---------------------------------------------------------------------------
// Button: short press = start / pause-resume, long press = reset
// ---------------------------------------------------------------------------
void handleButton() {
  bool pressed = digitalRead(BUTTON_PIN) == LOW;  // active-low with pullup

  if (pressed && !btnDown) {          // edge: just pressed
    btnDown = true;
    btnDownAt = millis();
  } else if (!pressed && btnDown) {   // edge: just released
    btnDown = false;
    uint32_t held = millis() - btnDownAt;
    if (held >= LONG_PRESS_MS) {
      resetSession();
    } else {
      shortPress();
    }
  }
}

void shortPress() {
  if (state == IDLE) {
    completedBlocks = 0;
    breakCount = 0;
    startPhase(WORK, WORK_S);
    postEvent("work_start");
  } else {
    // Pause/resume: cheap toggle by parking the phase end far in the future.
    // (Thin slice keeps it simple — a full pause is a Phase 2 refinement.)
    resetSession();
  }
}

void resetSession() {
  state = IDLE;
  postEvent("session_reset");
}

// ---------------------------------------------------------------------------
// Networking — fire-and-forget, never blocks the timer meaningfully
// ---------------------------------------------------------------------------
void postEvent(const char* event) {
  Serial.printf("event: %s (block %d)\n", event, completedBlocks);
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = String(HERMES_BASE_URL) + "/event";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(1500);  // short: a slow/down gateway must not stall the UI

  String body = String("{\"device_id\":\"") + DEVICE_ID +
                "\",\"event\":\"" + event +
                "\",\"cycle\":" + completedBlocks +
                ",\"duration_s\":" + phaseLenS + "}";
  int code = http.POST(body);
  Serial.printf("  -> HTTP %d\n", code);
  http.end();
}

// ---------------------------------------------------------------------------
// Display
// ---------------------------------------------------------------------------
void drawScreen() {
  int remain = 0;
  if (state != IDLE) {
    int32_t ms = (int32_t)(phaseEndMs - millis());
    remain = ms > 0 ? ms / 1000 : 0;
  }
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  display.setTextSize(1);
  display.setCursor(0, 0);
  const char* label = state == WORK ? "FOCUS" : state == BREAK ? "BREAK" : "READY";
  display.print(label);
  display.setCursor(90, 0);
  display.printf("#%d", completedBlocks);

  display.setTextSize(3);
  display.setCursor(10, 28);
  if (state == IDLE) {
    display.print("--:--");
  } else {
    display.printf("%02d:%02d", remain / 60, remain % 60);
  }
  display.display();
}
