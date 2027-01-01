import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip('librosa')
import rhythmcheck as rc, groove

SR = rc.SR
BAR = 2.24
GROUPS = np.array([0, 3, 6, 9, 12])      # бой 3+3+3+3+4


def chord(names, starts, dur):
    """Щипки: в каждом такте звучит аккорд names[i], удары - starts (с)."""
    y = np.random.default_rng(0).normal(0, 1e-4, int(dur * SR)); n = np.arange(int(.4 * SR))
    for t, c in zip(starts, names):
        for p in np.flatnonzero(rc.template(c)):
            i = int(t * SR); s = np.sin(2 * np.pi * 440 * 2 ** ((p - 9) / 12) * n / SR) * np.exp(-n / SR * 8)
            y[i:i + len(n)] += .2 * s[:len(y) - i]
    return y


def test_chords_repeat_and_comments():
    assert rc.chords(['# пианино', 'rest 0: Gm', 'two 60: D Gm x2', 'long 58: Bbm', 'hat 60: 8']) == ['Gm', 'D', 'Gm', 'D', 'Gm', 'Bbm']


def test_even_hat_fails_on_grouped_strokes():
    grid = 1 + BAR * np.arange(8); hits = np.concatenate([g + GROUPS * BAR / 16 for g in grid[:-1]])
    even = np.concatenate([g + np.arange(0, 16, 2) * BAR / 16 for g in grid[:-1]])
    ok = rc.on_strokes(even, hits); by = rc.slots(even, ok, grid)
    assert ok.mean() < .5 and by[0][0] == by[6][0] == by[12][0] == 100 and by[4][0] == by[8][0] == 0
    assert rc.on_strokes(hits, hits).all()


def test_late_bar_is_seen_by_chord_change():
    import librosa
    true = 1 + BAR * np.arange(8); names = ['Em', 'D', 'C', 'Em', 'D', 'C', 'Em', 'D']
    st = np.concatenate([g + GROUPS * BAR / 16 for g in true]); nm = [c for c in names for _ in GROUPS]
    y = chord(nm, st, true[-1] + 3); h = 256
    C = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=h, fmin=librosa.midi_to_hz(38), n_octaves=4); C = C / (C.sum(0) + 1e-9)
    d = lambda shift: np.median([rc.change_at(C, SR / h, true[i] + shift, BAR, names[i - 1], names[i]) for i in range(1, 7)])
    assert abs(d(0)) < .1 and -.45 < d(.35) < -.25


def test_groove_seats_notes_and_drops_lone_hats():
    grid = 1 + BAR * np.arange(4); s = BAR / 16; hits = np.concatenate([g + GROUPS * s for g in grid[:-1]])
    n = np.array([[1, 1.1, 36, 90], [1 + 4 * s, 1.1 + 4 * s, 42, 60], [1 + 7.5 * s, 1.1 + 7.5 * s, 42, 60], [1 + 12 * s + .05, 1.2 + 12 * s, 38, 90]])
    r, moved, gone, lone = groove.seat(n, hits, grid)
    assert gone == 1 and len(r) == 3 and moved == 1 and len(lone) == 1
    assert np.allclose(r[:, 0], [1, 1 + 3 * s, 1 + 12 * s])


def test_groove_keeps_chord_together():
    grid = 1 + BAR * np.arange(4); hits = grid[:-1] + .05
    r, *_ = groove.seat(np.array([[1, 2, 60, 80], [1.01, 2, 64, 80], [1.02, 2, 67, 80]]), hits, grid)
    assert np.allclose(np.diff(r[:, 0]), .01) and abs(r[0, 0] - 1.05) < 1e-6


def test_weak_pickup_before_strong_stroke():
    strong = 1 + .43 * np.arange(8); weak = strong - .13; hits = np.sort(np.r_[strong, weak]); acc = np.where(np.isin(hits, strong), 2., .8)
    assert rc.pickups(weak, hits, acc).all() and not rc.pickups(strong, hits, acc).any()
    assert not rc.pickups(weak, hits, np.ones(len(hits))).any()      # ровная сила - не подхват
