import numpy as np
import backvocal, organ

AM, C, G, E7 = {9, 0, 4}, {0, 4, 7}, {7, 11, 2}, {4, 8, 11, 2}
SC = {0, 2, 4, 5, 7, 9, 11}


def test_scale_drops_leading_tone():
    ch = [AM, C, G, E7, {4, 7, 11, 2}, {2, 5, 9, 0}]
    assert backvocal.scale_for(set().union(*ch), ch) == SC


def test_third_follows_chord():
    f = lambda pc, v, ch: backvocal.interval(pc, v, ch, SC)
    assert f(4, 3, C) == 3          # ми -> соль
    assert f(0, 3, AM) == 4         # до -> ми
    assert f(4, 3, E7) == 4         # ми -> соль-диез, а не соль
    assert f(4, -3, C) == -4        # ми -> до
    assert f(9, 8, C) == 12 and f(9, -8, C) == -12


def test_common_tones_are_tied():
    s = np.arange(6.) * 1.4
    slots = [('pad', 60, (9, AM)), ('pad', 60, (0, C)), ('end', 60, (9, AM))]
    n = organ.part(slots, s, 3)
    assert any(x[1] - x[0] > 2 for x in n if x[0] == 0)      # до и ми тянутся через смену
    assert all(48 <= x[2] <= 80 for x in n) and max(x[1] for x in n) == s[2] + 3


def test_no_overlap_of_same_note():
    s = np.arange(12.) * 1.4
    slots = [('push', 60, c) for c in ((0, C), (7, G), (4, E7), (9, AM))] * 2 + [('one', 60, (9, AM))]
    by = {}
    for a, b, k, _ in organ.part(slots, s, 3):
        assert b > a and a >= by.get(k, 0); by[k] = b
