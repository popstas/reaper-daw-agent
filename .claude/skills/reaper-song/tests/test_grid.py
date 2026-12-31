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
