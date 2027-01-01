import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pulse  # noqa: E402

CYCLE = [3, 3, 3, 3, 4]


def song(bars=6, u=.143, loud_pickup=()):
    """Сильные удары по циклу и слабый подхват за шестнадцатую; в тактах loud_pickup подхват перед тактом сильнее самой доли."""
    f, t, strong = np.zeros(int((bars * 16 * u + 1.5) * pulse.FR)), .7, []
    for b in range(bars):
        for p, g in enumerate(CYCLE):
            swap = p == 0 and b in loud_pickup
            f[int(round(t * pulse.FR))] = .8 if swap else 1.5
            if t > 1:
                f[int(round((t - u) * pulse.FR))] = 1.3 if swap else .5
            strong.append((t, p))
            t += g * u
    return f, strong


def check(f, strong):
    got = pulse.track(f, CYCLE, np.arange(.130, .160, .002), .5, strong[-1][0] + .1)
    assert len(got) == len(strong)
    for (t, p), (x, q) in zip(strong, got):
        assert p == q and abs(t - x) < .02


def test_follows_strong_strokes():
    check(*song())


def test_loud_pickup_does_not_shift_bar():
    check(*song(loud_pickup=(2, 4)))
