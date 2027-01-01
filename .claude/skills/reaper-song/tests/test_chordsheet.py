import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chordsheet as cs


@pytest.mark.parametrize('word,want', [('Hm', (11, 'm')), ('Bm', (11, 'm')), ('Bb', (10, '')), ('A#', (10, '')), ('Asus2', (9, 'sus2')),
                                       ('Dm(#5)', (2, 'm')), ('G(III)', (7, '')), ('Fdim', (5, 'dim')), ('Emaj7', (4, 'maj7')), ('G6', (7, '6')),
                                       ('Am/G', (9, 'm')), ('Туман', None), ('A', (9, ''))])
def test_chord(word, want):
    assert cs.chord(word) == want


def test_sheet_takes_only_chord_lines():
    text = 'Am                  F\nЯ всего лишь дерево\nКуплет:  G#m C#m E F# \nAm F  C  G6 x 2\nA я пою'
    assert [[cs.name(c) for c in r] for r in cs.sheet(text)] == [['Am', 'F'], ['G#m', 'C#m', 'E', 'F#'], ['Am', 'F', 'C', 'G6']]


def test_fit_finds_changes(tmp_path):
    sf = pytest.importorskip('soundfile'); import argparse, fit
    sr, seq = 22050, [(9, 'm'), (5, ''), (0, ''), (7, '')] * 3
    t = np.arange(int(1.5 * sr)) / sr; out = []
    for root, q in seq:
        out.append(sum(np.sin(2 * np.pi * 440 * 2 ** ((48 + root + p + o - 69) / 12) * t) for p in dict(cs.QUAL)[q] for o in (0, 12)) * np.exp(-t))
    sf.write(tmp_path / 'g.wav', np.concatenate(out) * .1, sr)
    a = argparse.Namespace(wav=str(tmp_path / 'g.wav'), shift=None, piano=None, tsv=str(tmp_path / 'o.tsv'))
    fit.run([seq[:4]], a, cs.name, dict(cs.QUAL))
    got = [l.split('\t') for l in open(a.tsv).read().splitlines()]
    assert [c for _, c in got] == ['Am', 'F', 'C', 'G'] * 3
    assert np.allclose([float(x) for x, _ in got], np.arange(12) * 1.5, atol=.15)


def test_form_marks():
    capo, parts = cs.form('(кап 2) (вступ) Em A - C C G D . C (x2) .. Em A D G - Hm')
    show = lambda gs: [(' '.join('+'.join(map(cs.name, s)) for s in g), n) for g, n in gs]
    assert capo == 2 and [p[0] for p in parts] == ['вступ', '', '']
    assert [show(p[1]) for p in parts] == [[('Em A', 1)], [('C C G D+C', 2), ('Em A D G', 1)], [('Bm', 1)]]
