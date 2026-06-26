"""
profile.py  --  Interactive controller profiler
Usage:
    python profile.py <joystick_index>

Saves results to profiles/controller_<index>_<safename>.json
"""

import sys
import os
import json
import time
import re
import threading
import pygame


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def safe_filename(s):
    return re.sub(r"[^\w\-]", "_", s)[:40]


def pump():
    """Pump events so SDL updates joystick state. Returns False if window closed."""
    for ev in pygame.event.get():
        if ev.type == pygame.QUIT:
            return False
    return True


def wait_key(joy, prompt, sample_secs=0.0):
    """
    Print prompt, then wait for the user to press ENTER on the keyboard.
    The keyboard read runs on a background thread so the main thread can keep
    pumping pygame events; without that, SDL state freezes on Windows.

    If sample_secs > 0, also collect axis samples during the wait.
    Returns a dict {axis_index: [samples]} when sampling, otherwise [].
    """
    n_axes = joy.get_numaxes()
    samples = {a: [] for a in range(n_axes)} if sample_secs > 0 else None

    print(prompt, end="", flush=True)

    entered = threading.Event()

    def _read():
        try:
            sys.stdin.readline()
        except Exception:
            pass
        entered.set()

    t = threading.Thread(target=_read, daemon=True)
    t.start()

    while not entered.is_set():
        if not pump():
            break
        if sample_secs > 0:
            for a in range(n_axes):
                samples[a].append(joy.get_axis(a))
        time.sleep(0.008)

    print()  # move to next line after Enter
    return samples if sample_secs > 0 else []


def wait_button_press(joy, prompt, timeout=20.0):
    """
    Print prompt, then wait for any gamepad button to be pressed and released.
    Returns list of button indices that were pressed, or [] on timeout.
    """
    print(prompt, flush=True)

    # Make sure all buttons are up first
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if not pump():
            return []
        if not any(joy.get_button(b) for b in range(joy.get_numbuttons())):
            break
        time.sleep(0.02)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pump():
            return []
        pressed = [b for b in range(joy.get_numbuttons()) if joy.get_button(b)]
        if pressed:
            # Wait for release
            while any(joy.get_button(b) for b in range(joy.get_numbuttons())):
                if not pump():
                    return pressed
                time.sleep(0.01)
            return pressed
        time.sleep(0.008)

    return []


def is_trigger_axis(samples):
    """
    XInput triggers (axes 4/5) rest at -1.0.  Flag an axis as a trigger only if
    its idle mean is within 0.05 of -1.0 AND it stays tightly there during the
    idle test.  A real analog axis that merely happened to settle near -1 would
    normally show movement once used, but during idle drift it would need to be
    physically stuck at -1 to be misclassified.
    """
    if not samples:
        return False
    mean = sum(samples) / len(samples)
    if abs(mean - (-1.0)) >= 0.05:
        return False
    deviation = max(abs(v - mean) for v in samples)
    return deviation < 0.02


def print_separator(title=""):
    line = "=" * 62
    if title:
        print(f"\n{line}\n  {title}\n{line}")
    else:
        print(line)


# ---------------------------------------------------------------------------
# Test 1: Idle drift
# ---------------------------------------------------------------------------

def test_idle_drift(joy, duration=3.0):
    print_separator("TEST 1 — Idle Drift")
    n_axes = joy.get_numaxes()
    if n_axes == 0:
        print("  No axes found — controller may be digital-only.")
        return {
            "axes": [],
            "max_drift": {},
            "resting_value": {},
            "no_event_warning": False,
        }

    print("  Keep ALL sticks centred, do NOT touch the controller.")
    print(f"  Sampling for {duration:.0f} seconds... ", end="", flush=True)

    samples = {a: [] for a in range(n_axes)}
    t_end = time.monotonic() + duration
    while time.monotonic() < t_end:
        if not pump():
            break
        for a in range(n_axes):
            samples[a].append(joy.get_axis(a))
        time.sleep(0.008)

    print("done.\n")

    max_drift = {}
    resting_value = {}
    trigger_axes = []

    for a in range(n_axes):
        vals = samples[a]
        mean = sum(vals) / len(vals)
        deviation = max(abs(v - mean) for v in vals)
        resting_value[str(a)] = round(mean, 5)

        if is_trigger_axis(vals):
            trigger_axes.append(a)
            print(
                f"  Axis {a}: resting≈{mean:+.4f}  max_deviation={deviation:.5f}  "
                "[TRIGGER — rests at -1, normal for LT/RT]"
            )
        else:
            max_drift[str(a)] = round(deviation, 5)
            status = "OK" if deviation < 0.02 else ("DRIFT" if deviation < 0.15 else "BAD DRIFT")
            print(
                f"  Axis {a}: resting≈{mean:+.4f}  max_deviation={deviation:.5f}  [{status}]"
            )

    # SDL on Windows returns stale zeros if the event loop is not running.
    all_zeros = all(
        all(abs(v) < 1e-6 for v in samples[a])
        for a in range(n_axes)
        if a not in trigger_axes
    )

    if all_zeros and n_axes > len(trigger_axes):
        print("\n  WARNING: all non-trigger axes read exactly 0.0.")
        print("  Controller may not be sending events. Check USB port / Bluetooth.")

    return {
        "axes": list(range(n_axes)),
        "max_drift": max_drift,
        "resting_value": resting_value,
        "no_event_warning": all_zeros,
    }


# ---------------------------------------------------------------------------
# Test 2: Stick range  (time-based sampling, no blocking input during hold)
# ---------------------------------------------------------------------------

HOLD_SECS = 2.0


def _sample_hold(joy, direction, n_axes, secs=HOLD_SECS):
    """Announce direction, sample axes for `secs` seconds, return snapshots."""
    print(f"\n  >>> Hold LEFT STICK fully {direction} for {secs:.0f}s... ", end="", flush=True)
    samples = {a: [] for a in range(n_axes)}
    t_end = time.monotonic() + secs
    while time.monotonic() < t_end:
        if not pump():
            break
        for a in range(n_axes):
            samples[a].append(joy.get_axis(a))
        time.sleep(0.008)
    print("done.")
    return samples


def test_stick_range(joy, drift_info):
    print_separator("TEST 2 — Stick Range")
    n_axes = joy.get_numaxes()
    if n_axes == 0:
        print("  No axes — skipping.")
        return {"mins": {}, "maxes": {}}

    # Re-identify trigger axes from the idle drift results so we don't try to
    # range-test LT/RT.  Real analog sticks almost never rest within 0.05 of -1.
    trigger_axes = set()
    for a_str, val in drift_info.get("resting_value", {}).items():
        if abs(val - (-1.0)) < 0.05:
            trigger_axes.add(int(a_str))

    # Only test the left thumbstick (axes 0 and 1 on XInput devices).
    axes_to_test = [a for a in range(min(n_axes, 2)) if a not in trigger_axes]
    if not axes_to_test:
        print("  All available axes appear to be triggers — skipping stick range.")
        return {"mins": {}, "maxes": {}}

    print("  Move the LEFT THUMBSTICK (the one under your left thumb), not the D-pad.")
    print("  Hold each direction firmly until the script says 'done'.")
    wait_button_press(joy, "  Press any controller button when ready...")

    mins = {str(a): 0.0 for a in axes_to_test}
    maxes = {str(a): 0.0 for a in axes_to_test}

    for direction in ["LEFT", "RIGHT", "UP (away from you)", "DOWN (toward you)"]:
        snap = _sample_hold(joy, direction, n_axes)
        for a in axes_to_test:
            lo = min(snap[a])
            hi = max(snap[a])
            if lo < mins[str(a)]:
                mins[str(a)] = lo
            if hi > maxes[str(a)]:
                maxes[str(a)] = hi

    print("\n  Results:")
    for a in axes_to_test:
        lo = mins[str(a)]
        hi = maxes[str(a)]
        span = hi - lo
        clean = "CLEAN" if span > 1.8 else ("PARTIAL" if span > 0.5 else "POOR/DIGITAL")
        print(f"  Axis {a}: min={lo:+.4f}  max={hi:+.4f}  span={span:.4f}  [{clean}]")

    return {"mins": mins, "maxes": maxes}


# ---------------------------------------------------------------------------
# Test 3: Button map  (waits for gamepad button, not keyboard Enter)
# ---------------------------------------------------------------------------

FACE_BUTTONS = [
    "A (Cross)", "B (Circle)", "X (Square)", "Y (Triangle)",
    "LB / L1", "RB / R1", "LT / L2 (if button)", "RT / R2 (if button)",
    "Start / Options", "Select / Share / Back",
    "L3 (left stick click)", "R3 (right stick click)",
]


def test_button_map(joy):
    print_separator("TEST 3 — Button Map")
    n_buttons = joy.get_numbuttons()
    print(f"  Controller reports {n_buttons} buttons.")
    if n_buttons == 0:
        return {"mapping": {}}

    n_to_test = min(n_buttons, len(FACE_BUTTONS))
    print("  Press each button on the CONTROLLER when prompted (timeout 20 s = skip).")
    print(f"  Testing {n_to_test} buttons.\n")

    mapping = {}
    for label in FACE_BUTTONS[:n_to_test]:
        pressed = wait_button_press(joy, f"  Press [{label}]  (or wait 20 s to skip)...")
        mapping[label] = pressed
        if pressed:
            print(f"    → button index(es): {pressed}")
        else:
            print("    → (timed out / skipped)")

    return {"mapping": mapping}


# ---------------------------------------------------------------------------
# Test 4: Latency
# ---------------------------------------------------------------------------

def test_latency(joy, duration=15.0):
    print_separator("TEST 4 — Latency Feel")
    print(f"  Press buttons repeatedly for {duration:.0f} seconds.")
    print("  Each press is timestamped.\n")

    events_log = []
    n_buttons = joy.get_numbuttons()
    prev = [False] * n_buttons
    if n_buttons:
        prev = [joy.get_button(b) for b in range(n_buttons)]

    t_end = time.monotonic() + duration
    poll_interval = 1.0 / 250  # ~250 Hz

    while time.monotonic() < t_end:
        if not pump():
            break

        cur = [joy.get_button(b) for b in range(n_buttons)] if n_buttons else []
        ts = time.time()
        for b in range(n_buttons):
            if cur[b] and not prev[b]:
                entry = {"time": round(ts, 4), "button": b}
                events_log.append(entry)
                ms = int((ts % 1) * 1000)
                print(f"  {time.strftime('%H:%M:%S', time.localtime(ts))}.{ms:03d}  button {b} PRESSED")

        prev = cur
        time.sleep(poll_interval)

    total = len(events_log)
    print(f"\n  Total button events captured: {total}")
    if total == 0:
        print("  WARNING: no button events — controller may not be sending data.")

    return {"events": events_log, "total_events": total}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python profile.py <joystick_index>")
        print("Run enumerate_controllers.py first to find the index.")
        sys.exit(1)

    idx = int(sys.argv[1])

    pygame.init()
    # A minimal display surface is required for SDL to deliver joystick events on Windows.
    pygame.display.set_mode((320, 80))
    pygame.display.set_caption(f"Controller Profiler — joystick {idx}")
    pygame.joystick.init()

    count = pygame.joystick.get_count()
    if idx >= count or idx < 0:
        print(f"Error: index {idx} out of range (found {count} controller(s)).")
        sys.exit(1)

    joy = pygame.joystick.Joystick(idx)

    info = {
        "index": idx,
        "name": joy.get_name(),
        "guid": joy.get_guid(),
        "axes": joy.get_numaxes(),
        "buttons": joy.get_numbuttons(),
        "hats": joy.get_numhats(),
    }

    print(f"\n{'='*62}")
    print("  Controller Profiler")
    print(f"  Index   : {info['index']}")
    print(f"  Name    : {info['name']}")
    print(f"  GUID    : {info['guid']}")
    print(f"  Axes    : {info['axes']}   Buttons: {info['buttons']}   Hats: {info['hats']}")
    print(f"{'='*62}")
    print("\n  A small window will open — keep it open but you don't need")
    print("  to click it.  All prompts are here in the terminal.\n")

    # Brief settle time so axes stabilise after init
    t_end = time.monotonic() + 0.5
    while time.monotonic() < t_end:
        if not pump():
            break
        time.sleep(0.02)

    results = {
        "controller_info": info,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }

    results["idle_drift"] = test_idle_drift(joy)
    results["stick_range"] = test_stick_range(joy, results["idle_drift"])
    results["button_map"] = test_button_map(joy)
    results["latency"] = test_latency(joy)

    os.makedirs("profiles", exist_ok=True)
    # Include the GUID in the filename so two "Xbox 360 Controller" devices
    # do not overwrite each other when profiled one at a time.
    guid_short = info["guid"][:8]
    fname = f"profiles/controller_{idx}_{safe_filename(info['name'])}_{guid_short}.json"
    with open(fname, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n{'='*62}")
    print(f"  Profile saved to: {fname}")
    print(f"{'='*62}\n")

    pygame.quit()


if __name__ == "__main__":
    main()
