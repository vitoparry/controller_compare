"""
compare_report.py  --  Load two (or more) profile JSONs and print a comparison.
Usage:
    python compare_report.py profiles/controller_0_Xbox*.json profiles/controller_1_Generic*.json
or just:
    python compare_report.py profiles/*.json
"""

import sys
import os
import json
import glob


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def score_detection(info):
    """Did the controller enumerate cleanly?"""
    if not info:
        return 0, "not detected"
    return 1, "yes"


def score_analog_axes(info, drift_data):
    """
    >=2 usable analog axes needed for throttle+steer.
    'Usable' means the axis has a span > 0.5 in the range test (not purely digital).
    Falls back to axis count if no range test data.
    """
    n_axes = info.get("axes", 0)
    if n_axes == 0:
        return 0, "DIGITAL-ONLY — no analog axes (on/off control only)"

    range_data = drift_data.get("stick_range", {})
    mins = range_data.get("mins", {})
    maxes = range_data.get("maxes", {})

    usable = 0
    if mins and maxes:
        for key in mins:
            span = maxes.get(key, 0) - mins.get(key, 0)
            if span > 0.5:
                usable += 1
        if usable == 0:
            return 0, f"DIGITAL-ONLY — {n_axes} axis(es) reported but span<0.5 on all (D-pad only)"
        elif usable < 2:
            return 1, f"MARGINAL — only {usable} usable analog axis (need >=2)"
        else:
            return 2, f"OK — {usable} usable analog axes"
    else:
        # no range data yet
        if n_axes >= 2:
            return 2, f"OK (assumed) — {n_axes} axes reported (run range test to confirm)"
        else:
            return 0, f"POOR — only {n_axes} axis(es) reported"


def score_drift(drift_data):
    """Lower max drift is better.  Returns (score 0-2, detail string)."""
    idle = drift_data.get("idle_drift", {})
    max_drift_map = idle.get("max_drift", {})

    if not max_drift_map:
        return 0, "no drift data"

    worst = max(float(v) for v in max_drift_map.values())
    if worst < 0.02:
        return 2, f"excellent (max drift {worst:.4f})"
    elif worst < 0.05:
        return 2, f"good (max drift {worst:.4f})"
    elif worst < 0.15:
        return 1, f"moderate drift {worst:.4f} — may need software deadzone"
    else:
        return 0, f"BAD drift {worst:.4f} — proportional steering unreliable"


def score_range(drift_data):
    """All tested axes should reach close to ±1."""
    range_data = drift_data.get("stick_range", {})
    mins = range_data.get("mins", {})
    maxes = range_data.get("maxes", {})
    if not mins:
        return 0, "no range data"

    clean = 0
    total = len(mins)
    for key in mins:
        span = maxes.get(key, 0) - mins.get(key, 0)
        if span > 1.8:
            clean += 1
    if clean == total:
        return 2, f"clean ±1 range on all {total} tested axes"
    elif clean > 0:
        return 1, f"partial — {clean}/{total} axes reach full ±1"
    else:
        return 0, "poor — no axis reaches ±1 (D-pad or miscalibrated)"


def score_buttons(drift_data):
    """Button map test — were buttons detected?"""
    btn_data = drift_data.get("button_map", {})
    mapping = btn_data.get("mapping", {})
    if not mapping:
        return 0, "no button data"
    detected = sum(1 for v in mapping.values() if v)
    total = len(mapping)
    if detected == total:
        return 2, f"all {total} tested buttons mapped cleanly"
    elif detected > 0:
        return 1, f"{detected}/{total} buttons detected"
    else:
        return 0, "no buttons detected during mapping test"


def score_latency(drift_data):
    lat = drift_data.get("latency", {})
    total = lat.get("total_events", None)
    if total is None:
        return 0, "no latency data"
    if total == 0:
        return 0, "WARNING: zero events — controller may not send data"
    elif total >= 10:
        return 2, f"responsive ({total} events captured)"
    else:
        return 1, f"few events ({total}) — may be sluggish or test was short"


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

SCORE_LABELS = {
    0: "FAIL",
    1: "MARGINAL",
    2: "PASS",
}

CATEGORIES = [
    ("Detected cleanly", "detection"),
    ("Analog axes (≥2 needed)", "analog"),
    ("Idle drift", "drift"),
    ("Stick range", "range"),
    ("Button mapping", "buttons"),
    ("Latency / events", "latency"),
]


def build_scores(profile):
    info = profile.get("controller_info", {})
    scores = {}

    det_s, det_d = score_detection(info)
    scores["detection"] = (det_s, det_d)

    ana_s, ana_d = score_analog_axes(info, profile)
    scores["analog"] = (ana_s, ana_d)

    drift_s, drift_d = score_drift(profile)
    scores["drift"] = (drift_s, drift_d)

    rng_s, rng_d = score_range(profile)
    scores["range"] = (rng_s, rng_d)

    btn_s, btn_d = score_buttons(profile)
    scores["buttons"] = (btn_s, btn_d)

    lat_s, lat_d = score_latency(profile)
    scores["latency"] = (lat_s, lat_d)

    return scores


def total_score(scores):
    return sum(s for s, _ in scores.values())


def recommend(profiles_and_scores):
    """Return the index (into the list) of the recommended controller, or -1."""
    best_idx = -1
    best_score = -1
    for i, (profile, scores) in enumerate(profiles_and_scores):
        # Hard disqualifier: digital-only
        if scores["analog"][0] == 0:
            continue
        ts = total_score(scores)
        if ts > best_score:
            best_score = ts
            best_idx = i
    return best_idx


def print_report(profiles):
    print("\n" + "=" * 80)
    print("  CONTROLLER COMPARISON REPORT")
    print("=" * 80)

    if not profiles:
        print("  No profiles loaded.")
        return

    all_scores = []
    for p in profiles:
        all_scores.append((p, build_scores(p)))

    # Header row
    name_w = 28
    col_w = 22
    names = [p.get("controller_info", {}).get("name", "Unknown")[:name_w] for p in profiles]

    header = " " * 30 + "".join(n.ljust(col_w) for n in names)
    print(header)
    print("-" * max(80, len(header)))

    for cat_label, cat_key in CATEGORIES:
        row = f"  {cat_label:<28}"
        for profile, scores in all_scores:
            s, detail = scores[cat_key]
            cell = f"[{SCORE_LABELS[s]}] {detail}"
            row += cell[:col_w - 1].ljust(col_w)
        print(row)

    # Totals
    print("-" * max(80, len(header)))
    row = f"  {'TOTAL (max 12)':<28}"
    for profile, scores in all_scores:
        ts = total_score(scores)
        row += f"{ts}/12".ljust(col_w)
    print(row)

    # Recommendation
    rec_idx = recommend(all_scores)
    print("\n" + "=" * 80)
    print("  RECOMMENDATION")
    print("=" * 80)

    if rec_idx == -1:
        print("  !! NONE of the tested controllers is suitable for proportional driving.")
        print("  At least one needs >=2 analog axes.  A digital-only pad gives only")
        print("  on/off control — the robot will lurch, not steer smoothly.")
    else:
        winner = profiles[rec_idx].get("controller_info", {}).get("name", "Unknown")
        print(f"  Recommended: [{rec_idx}] {winner}")
        ws = all_scores[rec_idx][1]

        # Flag important warnings even for the winner
        if ws["drift"][0] < 2:
            print(f"  !! Drift warning: {ws['drift'][1]}")
            print("     Apply a software deadzone (e.g. ignore |axis| < 0.1) in robot code.")
        if ws["analog"][0] == 1:
            print("  !! Only one usable analog axis detected — verify which axis is throttle/steer.")

        # Flag the losers
        for i, (p, scores) in enumerate(all_scores):
            if i == rec_idx:
                continue
            name = p.get("controller_info", {}).get("name", "Unknown")
            reason = []
            if scores["analog"][0] == 0:
                reason.append("DIGITAL-ONLY (no smooth steering)")
            if scores["drift"][0] == 0:
                reason.append("excessive drift")
            if not reason:
                reason.append(f"lower score ({total_score(scores)}/12)")
            print(f"  Not recommended: [{i}] {name} — {'; '.join(reason)}")

    print("=" * 80 + "\n")


def load_profile(path):
    with open(path) as f:
        return json.load(f)


def main():
    paths = []
    for arg in sys.argv[1:]:
        expanded = glob.glob(arg)
        if expanded:
            paths.extend(expanded)
        else:
            paths.append(arg)

    if not paths:
        # Try to auto-discover
        discovered = sorted(glob.glob("profiles/*.json"))
        if not discovered:
            print("Usage: python compare_report.py <profile1.json> [profile2.json ...]")
            print("No profiles found in ./profiles/ either.")
            sys.exit(1)
        print(f"Auto-loading {len(discovered)} profile(s) from ./profiles/")
        paths = discovered

    profiles = []
    for p in paths:
        if not os.path.exists(p):
            print(f"  WARNING: file not found: {p}")
            continue
        try:
            profiles.append(load_profile(p))
        except Exception as e:
            print(f"  WARNING: failed to load {p}: {e}")

    print_report(profiles)


if __name__ == "__main__":
    main()
