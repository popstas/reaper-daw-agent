import numpy as np
import piano


def test_quarters_are_even():
    q = piano.quarters(np.array([1., 2., 3.]))
    assert np.allclose(q, [.5, 1, 1.5, 2, 2.5, 3, 3.5])


def test_bar_starts_on_any_quarter(monkeypatch):
    monkeypatch.setattr(piano, 'downbeats', lambda y, sr, p, s: (np.arange(8.) + 1, None, 0.005))
    t = piano.chord_starts(None, 0, 2., 4, .55, 4)[0]
    assert np.allclose(t, [.5, 2.5, 4.5, 6.5, 8.5])
    assert np.allclose(piano.chord_starts(None, 0, 1., 4, 2.1)[0], np.arange(2., 9.))


def test_key_scale():
    assert piano.key_scale('Bm') == piano.key_scale('D') == {11, 1, 2, 4, 6, 7, 9}


def test_half_bar_chords(monkeypatch):
    monkeypatch.setattr(piano, 'downbeats', lambda y, sr, p, s: (np.arange(4.) * p + 1, None, 0.005))
    assert np.allclose(piano.chord_starts(None, 0, 2., 4, 1., 2)[0], [1, 3, 5, 7])
    assert np.allclose(piano.chord_starts(None, 0, 2., 4, 2., 2)[0], [2, 4, 6, 8])


def test_grid_file_and_uneven_smoothing(tmp_path, monkeypatch):
    monkeypatch.setattr(piano, 'downbeats', lambda y, sr, p, s: (None, 'acc', 0.005))
    f = tmp_path / 'g.txt'; f.write_text('# такты\n0:58 C\n60.1 G\n1:02 Am\n\n63 F\n65 C\n67.2 G\n69.2\n')
    t = piano.chord_starts(None, 0, None, 4, grid=f)[0]
    assert np.allclose(t, [58, 60.1, 62, 63, 65, 67.2, 69.2])
    s = piano.smooth(t)
    assert np.allclose(s[[2, 3]], [62, 63])           # рядом с полутактом не сдвинуты
    assert np.allclose(s[1], 60.05) and np.allclose(s[5], 67.15)
    f.write_text('3\n2\n')
    try: piano.read_grid(f); assert False
    except SystemExit: pass


def test_power_chord():
    import organ
    root, pcs, bs = piano.parse_chord('G5'); assert (root, pcs, bs) == (7, [7, 2], 7)
    prev = None
    for c in ('C5', 'G5', 'D#5', 'F#5/C#', 'Am', 'B5'):
        r, p, _ = piano.parse_chord(c); v = piano.right_hand(r, p, prev); prev = v
        assert {n % 12 for n in v} == set(p) and len(v) == len(p) and max(v) <= 69
        assert {n % 12 for n in organ.voicing((r, set(p)), None)} == set(p)
