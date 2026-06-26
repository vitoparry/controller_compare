# controller_compare

Identify and compare two (or more) gamepads for robot-car use.  
Uses **pygame** only — no drivers or platform SDKs required beyond what pygame installs.

---

## Requirements

```
pip install pygame
```

Python 3.8+ on Windows 11.  Plug in both controllers before running.

---

## Workflow

### Step 1 — Enumerate controllers

```
python enumerate_controllers.py
```

Prints a table of every connected joystick with its **index**, name, GUID, axis/button/hat counts.  
Note the index for each controller — you'll pass it to `profile.py`.

Example output:
```
Found 2 controller(s)

Idx   Name                                     GUID                                   Axes Buttons  Hats
----------------------------------------------------------------------------------------------
0     Xbox Wireless Controller                 7b053344...                               6      15     1
1     USB Gamepad                              03000000...                               4      12     1
```

### Step 2 — Profile each controller

Run once per controller.  The test takes ~3 min per pad and guides you interactively.

```
python profile.py 0
python profile.py 1
```

Each run saves a JSON file to `profiles/`.

**What the tests ask you to do:**

| Test | What you do | What it measures |
|---|---|---|
| Idle drift | Hold the controller still | How much axes wander at rest |
| Stick range | Push left stick to each edge | Whether axes reach a true ±1 |
| Button map | Press each face button | Which index each button fires |
| Latency feel | Mash buttons for 15 s | Event timestamps for visual inspection |

### Step 3 — Compare

```
python compare_report.py profiles/*.json
```

Prints a side-by-side table and a recommendation.

---

## Reading the report

### Detected cleanly (PASS / FAIL)

Did pygame enumerate the controller at all?  A FAIL here usually means a driver
issue or the dongle is not seated.

### Analog axes ≥ 2 (PASS / MARGINAL / FAIL)

**This is the most important metric for a robot car.**

Smooth proportional steering needs at least **two analog axes**: one for throttle
(forward/back) and one for steering (left/right).  If the pad has only a digital
D-pad, pygame still reports it as axes that snap to exactly −1, 0, or +1.
That gives binary on/off commands — the robot will lurch rather than steer smoothly.

`DIGITAL-ONLY` in this cell means you cannot do proportional driving with this pad.

### Idle drift (PASS / MARGINAL / FAIL)

How much the stick axes wander when you are not touching them.

| Drift value | Meaning |
|---|---|
| < 0.02 | Excellent — no deadzone needed |
| 0.02 – 0.05 | Good — a small software deadzone (ignore \|axis\| < 0.05) is enough |
| 0.05 – 0.15 | Moderate — deadzone 0.1–0.15 recommended |
| > 0.15 | Bad — the robot will creep even with the stick centred |

Cheap generic pads often drift 0.1–0.3.  Apply a deadzone in your robot code:

```python
def apply_deadzone(value, dz=0.10):
    if abs(value) < dz:
        return 0.0
    return (value - dz * (1 if value > 0 else -1)) / (1.0 - dz)
```

### Stick range (PASS / MARGINAL / FAIL)

Whether pushing the stick all the way produces a value near ±1.0.

Some cheap pads only reach ±0.7, meaning you can never command full speed.
The robot code should scale by the observed max if needed.

### Button mapping (PASS / MARGINAL / FAIL)

XInput pads (Xbox) use a standard button layout.  Generic DirectInput pads
often shuffle face buttons and may map L2/R2 as axes not buttons.  The profile
records the actual indices so you can hard-code the mapping in robot code.

### Latency / events (PASS / MARGINAL / FAIL)

How many button events were captured in the 15-second mash test.  Near-zero
events suggest the controller is not sending data (broken dongle, wrong mode,
or a USB enumeration ghost).

---

## Unit tests

```
python -m unittest test_scoring
```

Tests the scoring and recommendation logic with synthetic profiles:
clean XInput pad, a badly drifting pad, and a digital-only D-pad device.

---

## Project layout

```
controller_compare/
├── enumerate_controllers.py   # Step 1 — list all connected pads
├── profile.py                 # Step 2 — interactive test suite for one pad
├── compare_report.py          # Step 3 — side-by-side comparison + recommendation
├── test_scoring.py            # unittest suite (no hardware needed)
├── profiles/                  # JSON profiles written by profile.py
└── README.md
```
