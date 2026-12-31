import numpy as np
import chordcheck, piano


def test_repeat_with_third_is_not_neighbour():
    tpl = chordcheck.templates(['Bm', 'G', 'Em'], piano.parse_chord)
    c = np.full(12, .1); c[[11, 6]] = 1; c[2] = .8          # си, фа-диез, ре
    s = chordcheck.closeness(c, tpl); assert max(s, key=s.get) == 'Bm'
    c = np.full(12, .1); c[[11, 2, 7]] = 1
    s = chordcheck.closeness(c, tpl); assert max(s, key=s.get) == 'G'
    c = np.full(12, .1); c[[11, 6]] = 1                     # голая квинта
    assert chordcheck.closeness(c, tpl)['Bm'] > .95
