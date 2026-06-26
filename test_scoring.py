"""
test_scoring.py  --  unittest suite for compare_report scoring logic.
Run with:  python -m unittest test_scoring
"""

import unittest
from compare_report import (
    score_detection,
    score_analog_axes,
    score_drift,
    score_range,
    score_buttons,
    score_latency,
    total_score,
    recommend,
    build_scores,
)


# ---------------------------------------------------------------------------
# Synthetic profile builders
# ---------------------------------------------------------------------------

def make_profile(
    name="Test Controller",
    axes=4,
    buttons=10,
    hats=1,
    max_drift=None,     # dict axis_str -> float, or single float applied to all
    mins=None,          # dict axis_str -> float
    maxes=None,         # dict axis_str -> float
    button_mapping=None,
    latency_events=20,
):
    """Build a minimal profile dict that compare_report functions can consume."""
    if max_drift is None:
        max_drift = 0.01
    if isinstance(max_drift, (int, float)):
        max_drift = {str(a): max_drift for a in range(axes)}

    if mins is None:
        mins = {str(a): -1.0 for a in range(min(axes, 4))}
    if maxes is None:
        maxes = {str(a): 1.0 for a in range(min(axes, 4))}

    if button_mapping is None:
        button_mapping = {f"Button{i}": [i] for i in range(min(buttons, 4))}

    return {
        "controller_info": {
            "name": name,
            "guid": "aabbccdd00000000",
            "axes": axes,
            "buttons": buttons,
            "hats": hats,
        },
        "idle_drift": {
            "axes": list(range(axes)),
            "max_drift": max_drift,
            "resting_value": {str(a): 0.0 for a in range(axes)},
            "no_event_warning": False,
        },
        "stick_range": {
            "mins": mins,
            "maxes": maxes,
        },
        "button_map": {
            "mapping": button_mapping,
        },
        "latency": {
            "events": [{"time": 1.0, "button": 0}] * latency_events,
            "total_events": latency_events,
        },
    }


# --- Reference profiles -------------------------------------------------

CLEAN_XINPUT = make_profile(
    name="Xbox Wireless Controller",
    axes=6,
    buttons=15,
    hats=1,
    max_drift=0.008,
    mins={str(a): -1.0 for a in range(4)},
    maxes={str(a): 1.0 for a in range(4)},
    latency_events=30,
)

DRIFTING_PAD = make_profile(
    name="Drifting Generic Pad",
    axes=4,
    buttons=12,
    hats=1,
    max_drift=0.22,  # bad drift
    mins={str(a): -0.9 for a in range(4)},
    maxes={str(a): 0.9 for a in range(4)},
    latency_events=15,
)

DIGITAL_ONLY_PAD = make_profile(
    name="Digital D-pad Only",
    axes=0,          # no axes
    buttons=8,
    hats=1,
    max_drift={},    # no drift data
    mins={},
    maxes={},
    latency_events=5,
)

DIGITAL_AXIS_PAD = make_profile(
    name="Fake-Analog Pad (axes exist but only toggle ±1)",
    axes=2,
    buttons=8,
    hats=1,
    max_drift={str(a): 0.0 for a in range(2)},
    # Axes only ever hit -1 or 0 or +1 (span < 0.5 for each direction separately)
    mins={"0": 0.0, "1": 0.0},
    maxes={"0": 0.0, "1": 0.0},  # never moved — span = 0
    latency_events=8,
)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDetection(unittest.TestCase):

    def test_detected(self):
        s, _ = score_detection(CLEAN_XINPUT["controller_info"])
        self.assertEqual(s, 1)

    def test_not_detected(self):
        s, d = score_detection({})
        # empty dict is falsy — but score_detection receives {} which is truthy.
        # The actual "not detected" case is None.
        s2, _ = score_detection(None)
        self.assertEqual(s2, 0)


class TestAnalogAxes(unittest.TestCase):

    def test_xinput_passes(self):
        s, _ = score_analog_axes(CLEAN_XINPUT["controller_info"], CLEAN_XINPUT)
        self.assertEqual(s, 2)

    def test_digital_only_zero_axes(self):
        s, detail = score_analog_axes(DIGITAL_ONLY_PAD["controller_info"], DIGITAL_ONLY_PAD)
        self.assertEqual(s, 0)
        self.assertIn("DIGITAL", detail.upper())

    def test_fake_analog_flagged(self):
        s, detail = score_analog_axes(DIGITAL_AXIS_PAD["controller_info"], DIGITAL_AXIS_PAD)
        self.assertEqual(s, 0)
        self.assertIn("DIGITAL", detail.upper())


class TestDrift(unittest.TestCase):

    def test_excellent_drift(self):
        s, detail = score_drift(CLEAN_XINPUT)
        self.assertEqual(s, 2)

    def test_bad_drift(self):
        s, detail = score_drift(DRIFTING_PAD)
        self.assertEqual(s, 0)
        self.assertIn("BAD", detail.upper())

    def test_no_drift_data(self):
        profile = {"idle_drift": {"max_drift": {}}}
        s, _ = score_drift(profile)
        self.assertEqual(s, 0)

    def test_moderate_drift(self):
        profile = make_profile(max_drift=0.10)
        s, detail = score_drift(profile)
        self.assertEqual(s, 1)
        self.assertIn("moderate", detail.lower())


class TestRange(unittest.TestCase):

    def test_full_range_clean(self):
        s, _ = score_range(CLEAN_XINPUT)
        self.assertEqual(s, 2)

    def test_no_range_data(self):
        s, _ = score_range({"stick_range": {}})
        self.assertEqual(s, 0)

    def test_poor_range(self):
        profile = make_profile(
            mins={"0": -0.3, "1": -0.3},
            maxes={"0": 0.3, "1": 0.3},
        )
        s, _ = score_range(profile)
        self.assertEqual(s, 0)

    def test_partial_range(self):
        profile = make_profile(
            mins={"0": -1.0, "1": -0.3},
            maxes={"0": 1.0, "1": 0.3},
        )
        s, _ = score_range(profile)
        self.assertEqual(s, 1)


class TestButtons(unittest.TestCase):

    def test_all_buttons_mapped(self):
        s, _ = score_buttons(CLEAN_XINPUT)
        self.assertEqual(s, 2)

    def test_no_button_data(self):
        s, _ = score_buttons({"button_map": {}})
        self.assertEqual(s, 0)

    def test_partial_buttons(self):
        profile = make_profile(
            button_mapping={"A": [0], "B": [], "X": [2], "Y": []}
        )
        s, _ = score_buttons(profile)
        self.assertEqual(s, 1)

    def test_no_buttons_detected(self):
        profile = make_profile(button_mapping={"A": [], "B": []})
        s, _ = score_buttons(profile)
        self.assertEqual(s, 0)


class TestLatency(unittest.TestCase):

    def test_responsive(self):
        s, _ = score_latency(CLEAN_XINPUT)
        self.assertEqual(s, 2)

    def test_zero_events(self):
        profile = make_profile(latency_events=0)
        s, detail = score_latency(profile)
        self.assertEqual(s, 0)
        self.assertIn("zero", detail.lower())

    def test_few_events(self):
        profile = make_profile(latency_events=3)
        s, _ = score_latency(profile)
        self.assertEqual(s, 1)


class TestTotalScore(unittest.TestCase):

    def test_xinput_high_score(self):
        scores = build_scores(CLEAN_XINPUT)
        ts = total_score(scores)
        self.assertGreaterEqual(ts, 10)

    def test_digital_low_score(self):
        scores = build_scores(DIGITAL_ONLY_PAD)
        ts = total_score(scores)
        self.assertLessEqual(ts, 6)


class TestRecommendation(unittest.TestCase):

    def test_prefer_xinput_over_drifting(self):
        pair = [
            (CLEAN_XINPUT, build_scores(CLEAN_XINPUT)),
            (DRIFTING_PAD, build_scores(DRIFTING_PAD)),
        ]
        idx = recommend(pair)
        self.assertEqual(idx, 0, "Clean XInput should be preferred over drifting pad")

    def test_digital_only_disqualified(self):
        pair = [
            (DIGITAL_ONLY_PAD, build_scores(DIGITAL_ONLY_PAD)),
        ]
        idx = recommend(pair)
        self.assertEqual(idx, -1, "Digital-only pad should be disqualified (no analog axes)")

    def test_prefer_xinput_over_digital(self):
        pair = [
            (DIGITAL_ONLY_PAD, build_scores(DIGITAL_ONLY_PAD)),
            (CLEAN_XINPUT, build_scores(CLEAN_XINPUT)),
        ]
        idx = recommend(pair)
        self.assertEqual(idx, 1, "XInput should win when the other is digital-only")

    def test_both_digital_returns_none(self):
        d1 = make_profile(name="D1", axes=0, buttons=6, hats=1, max_drift={}, mins={}, maxes={})
        d2 = make_profile(name="D2", axes=0, buttons=8, hats=1, max_drift={}, mins={}, maxes={})
        pair = [
            (d1, build_scores(d1)),
            (d2, build_scores(d2)),
        ]
        idx = recommend(pair)
        self.assertEqual(idx, -1)


if __name__ == "__main__":
    unittest.main()
