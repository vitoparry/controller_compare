# Controller Service REST API — Integration Guide

**Version:** 1.0  
**Project:** `controller_compare`  
**Goal:** A clean, language-agnostic way to read a game controller and convert it into `throttle` / `steer` commands for a proportional-drive robot car.

> This document is a **proposed API contract and integration guide**. It can be implemented in Flask, FastAPI, Tornado, or any other Python/web framework you prefers.

---

## 1. What this API is

A small local HTTP service (written in Python + `pygame-ce`) that:

1. Connects to one game controller at a time.
2. Profiles / scores the controller (drift, range, buttons, latency).
3. Exposes the current stick/button state as JSON.
4. Maps the left thumbstick to `steer` (-1 … +1) and `throttle` (-1 … +1).
5. Streams state over WebSocket for real-time robot control.

> **Why REST + WebSocket?**
> - Use **REST** for setup, profiles, and scoring.
> - Use **WebSocket** for real-time control. Polling at 60 Hz over HTTP adds latency; a WebSocket gives a steady ~60 Hz stream with one connection.

---

## 2. Proposed base URL



```
http://127.0.0.1:5000
```

The service must open a small SDL window (required on Windows for joystick events) and keep it open while driving.

---

## 3. Quick start

1. Plug in **only** the controller you want to use (generic USB gamepad or Xbox).
2. Start the controller service on the chosen computer.
3. Check it is healthy:
   ```bash
   curl http://127.0.0.1:5000/health
   ```
4. Open the WebSocket stream in your robot code and start reading `steer` / `throttle`.

---

## 4. Endpoint reference

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Is the service running and is a controller connected? |
| `GET` | `/controllers` | List currently plugged-in controllers |
| `POST` | `/controllers/{index}/select` | Pick which controller to use |
| `GET` | `/controllers/active` | Info about the active controller |
| `GET` | `/controllers/active/state` | Current axes + buttons (one-shot) |
| `GET` | `/controllers/active/drive` | Mapped `throttle`, `steer`, `brake`, etc. |
| `GET` | `/controllers/active/profile` | Full profile JSON (same schema as `profile.py`) |
| `GET` | `/controllers/active/scores` | Numeric scores used by `compare_report.py` |
| `GET` | `/profiles` | List saved profile JSON files |
| `GET` | `/profiles/{guid}` | Load a saved profile by GUID |
| `POST` | `/profiles/recommend` | Compare saved profiles and recommend the best one |
| `WS` | `/ws/controllers/active` | Real-time state stream |

---

## 5. Detailed endpoints

### 5.1 `GET /health`

```bash
curl http://127.0.0.1:5000/health
```

**200 OK**

```json
{
  "status": "ok",
  "controller_connected": true,
  "active_controller": {
    "index": 0,
    "name": "Xbox 360 Controller",
    "guid": "03008d705e0400008e02000000007200"
  }
}
```

---

### 5.2 `GET /controllers`

List every controller SDL can see right now.

```bash
curl http://127.0.0.1:5000/controllers
```

**200 OK**

```json
{
  "count": 1,
  "controllers": [
    {
      "index": 0,
      "name": "Xbox 360 Controller",
      "guid": "03008d705e0400008e02000000007200",
      "axes": 6,
      "buttons": 11,
      "hats": 1
    }
  ]
}
```

---

### 5.3 `POST /controllers/{index}/select`

Choose the controller the service will read from. Use this when more than one controller is plugged in.

```bash
curl -X POST http://127.0.0.1:5000/controllers/0/select
```

**200 OK**

```json
{
  "index": 0,
  "name": "Xbox 360 Controller",
  "guid": "03008d705e0400008e02000000007200"
}
```

**404 Not Found** — index out of range.

---

### 5.4 `GET /controllers/active`

Metadata for the currently active controller.

```bash
curl http://127.0.0.1:5000/controllers/active
```

**200 OK**

```json
{
  "index": 0,
  "name": "Xbox 360 Controller",
  "guid": "03008d705e0400008e02000000007200",
  "axes": 6,
  "buttons": 11,
  "hats": 1
}
```

---

### 5.5 `GET /controllers/active/state`

Snapshot of raw axes and buttons.

```bash
curl http://127.0.0.1:5000/controllers/active/state
```

**200 OK**

```json
{
  "timestamp": 1719181234.567,
  "axes": [0.12, -0.05, 0.0, 0.0, -1.0, -1.0],
  "buttons": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  "hats": [[0, 0]]
}
```

---

### 5.6 `GET /controllers/active/drive`

The **most useful endpoint for the robot car**. Returns human-readable drive values.

```bash
curl http://127.0.0.1:5000/controllers/active/drive
```

**200 OK**

```json
{
  "timestamp": 1719181234.567,
  "steer": 0.12,
  "throttle": -0.05,
  "brake": false,
  "boost": false,
  "estop": false,
  "deadzoned": false
}
```

**Field meanings**

| Field | Range | Meaning |
|-------|-------|---------|
| `steer` | `-1.0` … `+1.0` | Left / right. `-1` = full left, `+1` = full right. |
| `throttle` | `-1.0` … `+1.0` | Forward / reverse. `+1` = full forward, `-1` = full reverse. |
| `brake` | `true` / `false` | Mapped to a button, e.g. `B`. |
| `boost` | `true` / `false` | Mapped to a button, e.g. `RB`. |
| `estop` | `true` / `false` | Emergency stop, mapped to `Start + Select` together or a dedicated button. |
| `deadzoned` | `true` / `false` | `true` if the stick is inside the deadzone and both outputs are `0`. |

**Default mapping (XInput / generic USB gamepad)**

| Controller input | Drive output |
|------------------|--------------|
| Left stick X (axis 0) | `steer` |
| Left stick Y (axis 1) | `throttle` (inverted so up = forward) |
| A button (0) | not used by default |
| B button (1) | `brake` |
| RB button (5) | `boost` |
| Start + Select (6+7 held together) | `estop` |

you can change the mapping in `controller_service.py` by editing the `DRIVE_MAPPING` dict.

---

### 5.7 `GET /controllers/active/profile`

Returns the full profile JSON for the active controller. Schema is the same as the JSON files saved by `profile.py`.

```bash
curl http://127.0.0.1:5000/controllers/active/profile
```

**200 OK** — see section 7 for the schema.

---

### 5.8 `GET /controllers/active/scores`

Returns the numeric scores used by `compare_report.py`.

```bash
curl http://127.0.0.1:5000/controllers/active/scores
```

**200 OK**

```json
{
  "total": 11,
  "max": 12,
  "categories": {
    "detection": {"score": 1, "detail": "yes"},
    "analog": {"score": 2, "detail": "OK — 2 usable analog axes"},
    "drift": {"score": 2, "detail": "excellent (max drift 0.0078)"},
    "range": {"score": 2, "detail": "clean ±1 range on all 2 tested axes"},
    "buttons": {"score": 2, "detail": "all 8 tested buttons mapped cleanly"},
    "latency": {"score": 2, "detail": "responsive (23 events captured)"}
  }
}
```

---

### 5.9 `GET /profiles`

List saved profiles.

```bash
curl http://127.0.0.1:5000/profiles
```

**200 OK**

```json
{
  "profiles": [
    {
      "guid": "03008d705e0400008e02000000007200",
      "name": "Xbox 360 Controller",
      "file": "profiles/controller_0_Xbox_360_Controller_03008d70.json"
    }
  ]
}
```

---

### 5.10 `GET /profiles/{guid}`

Load a saved profile by GUID.

```bash
curl http://127.0.0.1:5000/profiles/03008d705e0400008e02000000007200
```

**200 OK** — profile JSON.  
**404 Not Found** — GUID not found.

---

### 5.11 `POST /profiles/recommend`

Compares all saved profiles and recommends the best controller for proportional driving.

```bash
curl -X POST http://127.0.0.1:5000/profiles/recommend
```

**200 OK**

```json
{
  "recommended_guid": "03008d705e0400008e02000000007200",
  "recommended_name": "Xbox 360 Controller",
  "reason": "higher score (11/12 vs 9/12)",
  "profiles": [
    {
      "guid": "03008d705e0400008e02000000007200",
      "name": "Xbox 360 Controller",
      "total_score": 11
    },
    {
      "guid": "03007be95e0400008e02000000007200",
      "name": "Xbox 360 Controller",
      "total_score": 9
    }
  ]
}
```

---

## 6. Real-time control: WebSocket `/ws/controllers/active`

For driving, do **not** poll `/drive` in a loop. Use the WebSocket stream.

### 6.1 Connect

```
ws://127.0.0.1:5000/ws/controllers/active
```

### 6.2 Messages from server

About every 16 ms (60 Hz) the server sends a JSON message:

```json
{
  "timestamp": 1719181234.567,
  "steer": 0.12,
  "throttle": -0.05,
  "brake": false,
  "boost": false,
  "estop": false,
  "deadzoned": false
}
```

### 6.3 Python client example (robot side)

```python
import asyncio
import json
import websockets

async def drive():
    uri = "ws://127.0.0.1:5000/ws/controllers/active"
    async with websockets.connect(uri) as ws:
        async for message in ws:
            cmd = json.loads(message)
            steer = cmd["steer"]
            throttle = cmd["throttle"]
            brake = cmd["brake"]
            estop = cmd["estop"]

            if estop:
                robot.motors.stop()
                continue

            left_motor = throttle + steer
            right_motor = throttle - steer
            robot.set_motors(left_motor, right_motor)

asyncio.run(drive())
```

> Note: clamp `left_motor` and `right_motor` to `-1.0 … +1.0` inside `robot.set_motors`.

---

## 7. Profile JSON schema

`/controllers/active/profile` and `/profiles/{guid}` return this structure:

```json
{
  "controller_info": {
    "index": 0,
    "name": "Xbox 360 Controller",
    "guid": "03008d705e0400008e02000000007200",
    "axes": 6,
    "buttons": 11,
    "hats": 1
  },
  "timestamp": "2026-06-23T22:55:00",
  "idle_drift": {
    "axes": [0, 1, 2, 3, 4, 5],
    "max_drift": {
      "0": 0.0078,
      "1": 0.0078,
      "2": 0.0,
      "3": 0.0
    },
    "resting_value": {
      "0": 0.0,
      "1": 0.0078,
      "2": 0.0,
      "3": 0.0078,
      "4": -1.0,
      "5": -1.0
    },
    "no_event_warning": false
  },
  "stick_range": {
    "mins": {
      "0": -1.0,
      "1": -1.0
    },
    "maxes": {
      "0": 1.0,
      "1": 1.0
    }
  },
  "button_map": {
    "mapping": {
      "A (Cross)": [0],
      "B (Circle)": [1],
      "X (Square)": [2],
      "Y (Triangle)": [3],
      "LB / L1": [4],
      "RB / R1": [5],
      "Start / Options": [7],
      "Select / Share / Back": [6],
      "L3 (left stick click)": [8]
    }
  },
  "latency": {
    "events": [
      {"time": 1719181234.1, "button": 0},
      {"time": 1719181234.5, "button": 1}
    ],
    "total_events": 23
  }
}
```

**Important fields**

| Field | Why it matters |
|-------|----------------|
| `controller_info.guid` | The only reliable way to tell the generic USB gamepad and Xbox apart. |
| `idle_drift.max_drift` | Big numbers mean the stick drifts when centered. Use a deadzone if > 0.02. |
| `stick_range.mins / maxes` | Should reach near `±1.0`. If span is small, the stick is not truly analog. |
| `latency.total_events` | `0` means the controller is not sending events (focus / driver issue). |

---

## 8. Deadzone and mapping logic

you should apply a deadzone in the robot code. The service already applies one before sending `/drive` and WebSocket values, but double-checking on the robot side is safer.

```python
DEADZONE = 0.10  # ignore anything below 10%

def apply_deadzone(value):
    if abs(value) < DEADZONE:
        return 0.0
    # Rescale so full stick still reaches ±1.0
    return (value - DEADZONE * (1 if value > 0 else -1)) / (1.0 - DEADZONE)
```

**Recommended mapping**

| Physical input | Robot value | Notes |
|----------------|-------------|-------|
| Left stick left/right | `steer` | Use axis 0 directly. |
| Left stick up/down | `throttle` | Invert axis 1 so up = forward. |
| Right trigger (axis 5) | optional extra throttle | Only if you wants trigger throttle. |
| B button | `brake` | Hard stop. |
| Start + Select | `estop` | Kill switch. |

---

## 9. Error responses

All errors return JSON:

```json
{
  "error": "short error code",
  "message": "human readable explanation"
}
```

| Status | When |
|--------|------|
| `400 Bad Request` | Invalid controller index or malformed request. |
| `404 Not Found` | Controller index or GUID does not exist. |
| `409 Conflict` | No controller is connected. |
| `500 Internal Server Error` | SDL/pygame error. |

---

## 10. Deployment notes

1. **One controller at a time.** Cheap XInput clones like the generic USB gamepad can conflict with a real Xbox receiver if both are plugged in. Unplug the one you are not using.
2. **Keep the SDL window open.** On Windows, `pygame-ce` needs a display surface to receive joystick events. Minimize it, but do not close it.
3. **Run the service on the laptop.** The robot can connect over the local network; for a simple car it is easiest to run the service on the same computer that sends motor commands.
4. **Use the WebSocket for driving.** REST is fine for setup and diagnostics; WebSocket is for real-time control.
5. **Add `estop`.** Always wire a physical or controller-based emergency stop before letting the car drive itself.

---

## 11. Files in this project

| File | Purpose |
|------|---------|
| `controller_service.py` | The HTTP + WebSocket service that implements this API (to be created by you). |
| `profile.py` | Interactive profiler; saves `profiles/*.json`. |
| `compare_report.py` | Side-by-side scoring report. |
| `snake.py` | Fun demo game for the video. |
| `API_INTEGRATION.md` | This document. |

---

## 12. Next steps

1. Decide if you want the service to run on the laptop or directly on the robot’s computer.
2. Implement the WebSocket client in your robot code.
3. Tune `DEADZONE` and `throttle`/`steer` mapping to match his motor driver.
4. Test with your preferred controller first.
