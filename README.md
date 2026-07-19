# FocusStone

A Pomodoro focus timer with stretch exercises, voice reminders, and a break activity planner. Works in your browser on PC and phone — no install needed.

Optionally connects to a physical ESP32 button for a tangible desk timer experience.

## Features

- **25/5 Pomodoro timer** with long breaks every 4 blocks (all configurable)
- **Full-screen alerts** with repeating alarm when a phase ends — you won't miss it
- **Voice announcements** — your phone speaks "Time for a break!" or "Time to go back to your desk!" (toggle on/off)
- **12 stretch routines** across neck, shoulders, back, wrists, eyes, legs, and full body — randomly suggested each break
- **Break activity planner** — add custom activities (drink water, walk, garden), check them off; persists across sessions
- **10 quick-pick suggestions** — one tap to add common break activities
- **Mobile-responsive** — works on phones with touch-friendly buttons (44px+ tap targets)
- **Browser notifications** — alerts even when the tab is in the background
- **Tab title countdown** — see the timer in your browser tab bar
- **Deterministic core** — the timer never depends on a network or API key

## Quick start (no hardware needed)

### 1. Install dependencies

```bash
pip install fastapi uvicorn pydantic
```

### 2. Start the server

```bash
cd focusstone
python -m uvicorn hermes.server:app --host 0.0.0.0 --port 8787
```

### 3. Open in your browser

```
http://localhost:8787
```

That's it. Click **Start Focus** to begin your first 25-minute block.

## Use on your phone

Your phone and PC must be on the **same Wi-Fi network**.

### 1. Find your PC's IP

**Windows:**
```powershell
(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -eq 'Wi-Fi' }).IPAddress
```

**Mac/Linux:**
```bash
hostname -I | awk '{print $1}'
```

### 2. Allow through firewall (Windows only, run as Administrator once)

```powershell
New-NetFirewallRule -DisplayName "FocusStone Hermes" -Direction Inbound -Protocol TCP -LocalPort 8787 -Action Allow
```

### 3. Open on your phone

```
http://<your-pc-ip>:8787
```

### 4. Enable voice reminders

1. Tap **Start Focus** once (unlocks audio on mobile)
2. Tap **Voice > On**
3. Allow notifications if prompted

Now you can walk away during breaks and your phone will announce out loud when it's time to come back.

### 5. Add to Home Screen (optional)

- **iPhone:** Safari > Share > "Add to Home Screen"
- **Android:** Chrome > Menu > "Add to Home Screen"

## How the timer works

| Phase | Duration | What happens |
|-------|----------|-------------|
| **Work** | 25 min | Focus mode on, countdown runs, tab shows remaining time |
| **Short break** | 5 min | Alert fires with alarm + voice + stretch suggestion |
| **Long break** | 15 min | Every 4th block gets a longer break |

Cycle: `Work 25m > Break 5m > Work 25m > Break 5m > Work 25m > Break 5m > Work 25m > Long Break 15m > repeat`

When a phase ends:
- Full-screen overlay with pulsing alert
- Repeating chime alarm (every 2.5s)
- Voice announcement (every 12s, if enabled)
- Browser notification
- Tab title flashes

## Configuration

Set environment variables before starting the server:

```bash
# Timer durations (in seconds)
export FOCUSSTONE_WORK_S=1500        # 25 min (default)
export FOCUSSTONE_BREAK_S=300        # 5 min (default)
export FOCUSSTONE_LONG_BREAK_S=900   # 15 min (default)
export FOCUSSTONE_LONG_EVERY=4       # long break every N blocks

# Focus mode (optional — plug in your own DND command)
export FOCUS_ON_CMD='your-dnd-on-command'
export FOCUS_OFF_CMD='your-dnd-off-command'

# AI enrichment (optional — block summaries via Claude)
export ANTHROPIC_API_KEY='sk-ant-...'
```

**PowerShell (Windows):**
```powershell
$env:FOCUSSTONE_WORK_S = 1500
$env:FOCUSSTONE_BREAK_S = 300
python -m uvicorn hermes.server:app --host 0.0.0.0 --port 8787
```

## ESP32 hardware setup (optional)

For a physical desk button that drives the timer:

### Wiring

```
ESP32 GPIO0 (BOOT) ── Button ── GND
ESP32 GPIO21 (SDA) ── SSD1306 OLED SDA
ESP32 GPIO22 (SCL) ── SSD1306 OLED SCL
ESP32 3.3V ───────── SSD1306 VCC
ESP32 GND ──────────── SSD1306 GND
```

### Flash

1. Copy `firmware/config.example.h` to `firmware/config.h` and fill in your Wi-Fi credentials + PC's LAN IP
2. Arduino IDE: install **Adafruit SSD1306** + **Adafruit GFX**, select your ESP32 board
3. Flash `firmware/focusstone.ino`

**Controls:** short press = start/cycle, hold >1s = reset session.

The device runs its own on-device timer and POSTs state changes to the server. If the server is unreachable, the device timer keeps running (fail-open).

## Architecture

```
[Browser / Phone]          [ESP32 button + OLED]
       |                          |
       |    same Wi-Fi            |  Wi-Fi HTTP POST
       v                          v
  [Hermes gateway on your PC — localhost:8787]
       |
       |  (optional, BYOK)
       v
  [Claude AI — block summaries]
```

- **Browser dashboard** — full Pomodoro UI, exercises, planner, voice (all client-side JS)
- **Hermes gateway** — FastAPI server handling events, worklog, focus toggle
- **ESP32 device** — physical button + OLED, on-device timer, fire-and-forget POST
- **AI layer** — optional Claude integration for block summaries (bring your own API key)

## Standalone PWA (no server needed)

The `pwa/` directory contains a standalone version that works entirely in your browser — no Python, no server, no install.

### Deploy to Cloudflare Pages (or any static host)

1. Push this repo to GitHub
2. Go to [Cloudflare Pages](https://pages.cloudflare.com) > **Create a project** > Connect your repo
3. Set **Build output directory** to `pwa`
4. Deploy — your app is live at `your-project.pages.dev`

Or just open `pwa/index.html` directly in your browser.

The PWA version saves your worklog and break activities to localStorage. It supports offline use via service worker and can be installed as an app on desktop and mobile ("Add to Home Screen").

## Project layout

```
firmware/          ESP32 Arduino sketch (on-device timer, OLED, Wi-Fi POST)
hermes/
  server.py        FastAPI gateway (endpoints: /, /event, /config, /health, /log)
  core.py          Deterministic Pomodoro core (state machine, worklog, focus toggle)
  dashboard.html   Web UI (timer, exercises, planner, voice, alerts)
  focus_windows.py Windows focus mode toggle (marker file + escape hatch)
  ai.py            BYOK AI enrichment (optional, fail-open)
  headroom_utils.py  Context compression for AI calls
  requirements.txt
  logs/            Daily Markdown worklogs (git-ignored)
pwa/
  index.html       Standalone PWA (no server, localStorage worklog)
  manifest.json    PWA manifest (installable app)
  sw.js            Service worker (offline support)
```

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Web dashboard |
| `POST` | `/event` | Report a state transition (`work_start`, `break_start`, `break_end`, `session_reset`) |
| `GET` | `/config` | Timer durations + task queue |
| `GET` | `/health` | Server status + session state |
| `GET` | `/log` | Today's raw worklog |

## License

MIT
