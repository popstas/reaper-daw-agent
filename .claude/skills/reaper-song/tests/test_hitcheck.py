import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip('librosa')
import hitcheck as hc

SR = 22050


def clicks(times, dur, weak=()):
    y = np.random.default_rng(0).normal(0, 1e-4, int(dur * SR)); n = np.arange(int(.12 * SR))
    for ts, g in ((times, 1.0), (weak, .02)):
        for t in ts:
            i = int(t * SR); y[i:i + len(n)] += g * np.sin(2 * np.pi * 220 * n / SR) * np.exp(-n / SR * 40)
    return y


def test_even_then_grouped():
    even = np.arange(0, 16, .27) + .5; bar = np.cumsum([0, .41, .41, .41, .41, .55] * 7)
    bar = np.concatenate([17 + 2.19 * k + np.array([0, .41, .82, 1.23, 1.64]) for k in range(7)])
    x, _ = hc.strokes(clicks(np.r_[even, bar], 34), SR)
    assert abs(hc.pattern(x, 0, 8) - .27) < .02 and abs(hc.pattern(x, 18, 26) - .41) < .02


def test_grouped_strokes_miss_even_grid():
    hat = np.arange(1, 30, .27)
    same, _ = hc.misses(1 + .27 * np.array([0, 2, 3, 5, 8, 10, 11, 13]), hat)
    other, near = hc.misses(1 + np.arange(20) * .405, hat)
    assert same == [] and len(other) == len(near) / 2


def test_silence_of_drums_is_not_a_grid():
    hat = np.r_[np.arange(1, 5, .27), np.arange(20, 25, .27)]
    bad, near = hc.misses(np.array([10., 12.1, 13.3]), hat)
    assert bad == [] and len(near) == 0


def test_fitgrid_pulls_bars_to_strokes():
    import fitgrid
    true = np.arange(20) * 2.0 + 1 + .05 * np.sin(np.arange(20))
    x = np.concatenate([a + (z - a) * np.array([0, 2, 3, 5, 6]) / 8 for a, z in zip(true, true[1:])]) + fitgrid.LAG
    b0 = true.copy(); b0[7:10] += .09; b0[14] -= .08
    b = fitgrid.fit(b0, x)
    assert np.abs(b[1:-1] - true[1:-1]).max() < .03


def test_step_is_local():
    g, _ = hc.grid(np.r_[1, 1.54, 2.08, 2.49, 2.90])       # четверти, потом удары через 3/16
    assert np.allclose(g[:5], [1, 1.27, 1.54, 1.81, 2.08]) and 2.49 in np.round(g, 3)


def test_sixteenths_are_syncopation():
    hat = np.arange(1, 20, .28); x = np.r_[hat[3:40], hat[5:20] + .14, hat[30:36] + .08]
    bad, _ = hc.misses(np.sort(x), hat)
    assert len(bad) == 21 and len(hc.between(bad, hat)) == 15


def test_reverse_tells_hit_from_gap():
    bar = np.arange(1, 40, 1.6); x = np.sort(np.r_[bar, bar + .4, bar + 1.2]) + .023
    assert hc.reverse(x, bar)[0] == 1 and hc.reverse(x, bar + .8)[0] == 0
