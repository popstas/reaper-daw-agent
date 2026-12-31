import bass

AM, E7, C = (9, {9, 0, 4}), (4, {4, 8, 11, 2}), (0, {0, 4, 7})
SCALE = {9, 0, 4, 8, 11, 2, 7, 5}


def test_low_root_in_first_octave():
    assert [bass.low_root(p) for p in (4, 7, 9, 0, 2, 3)] == [28, 31, 33, 36, 38, 39]


def test_walk_approaches_next_root():
    n = bass.bar('walk', E7, AM, SCALE)
    assert [x[2] for x in n[:2]] == [28, 35]
    assert n[2][2] == 32            # соль-диез, вводный тон из E7


def test_walk_same_chord_takes_octave_or_fifth():
    assert bass.bar('walk', AM, AM, SCALE)[2][2] == 45
    assert bass.bar('walk', (2, {2, 5, 9, 0}), (2, {2, 5, 9, 0}), SCALE)[2][2] == 45   # октава выше диапазона


def test_monophonic_and_in_range():
    for st in bass.STYLES:
        for cur in (AM, E7, C):
            for nxt in (AM, E7, C, None):
                b = bass.bar(st, cur, nxt, SCALE)
                assert all(x[1] <= y[0] for x, y in zip(b, b[1:]))
                assert all(bass.LOW <= x[2] <= bass.HIGH for x in b)


def test_accents_move_notes():
    assert [x[0] for x in bass.bar('pulse', AM, C, SCALE, (0, 2, 6))] == [0, 2, 6]
    assert [x[0] for x in bass.bar('walk4', AM, C, SCALE)] == [0, 2, 4, 6]
