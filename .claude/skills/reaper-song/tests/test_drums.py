import os, subprocess, sys
import numpy as np
import pytest
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_short_bar_and_waltz(tmp_path):
    sf = pytest.importorskip('soundfile')
    sf.write(tmp_path / 'g.wav', np.random.default_rng(1).normal(0, .01, 22050 * 12), 22050)
    (tmp_path / 'grid.txt').write_text('1\n3\n4\n5.5\n7\n')
    (tmp_path / 'd.txt').write_text('beat 70: 1\nbeat/4 70: 1\nwaltz/6 60: 2\n')
    r = subprocess.run([sys.executable, D + '/drums.py', str(tmp_path / 'g.wav'), '--grid', str(tmp_path / 'grid.txt'), '--song', str(tmp_path / 'd.txt'), '-o', str(tmp_path / 'o.tsv')], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    n = np.loadtxt(tmp_path / 'o.tsv')
    hit = lambda a, b, note: n[(n[:, 0] >= a - .15) & (n[:, 0] < b - .15) & (n[:, 2] == note), 0]
    assert len(hit(1, 3, 38)) == 1 and len(hit(3, 4, 38)) == 0      # малый на 5-й восьмой, в полутакте его нет
    assert abs(hit(3, 4, 36)[1] - hit(3, 4, 36)[0] - .75) < .1       # 4-я восьмая полутакта - через 3/4 его длины
    assert len(hit(4, 5.5, 37)) == 2


def test_backbeat_on_two_and_four(tmp_path):
    sf = pytest.importorskip('soundfile')
    sf.write(tmp_path / 'g.wav', np.random.default_rng(1).normal(0, .01, 22050 * 8), 22050)
    (tmp_path / 'grid.txt').write_text('1\n3\n5\n')
    (tmp_path / 'd.txt').write_text('back 70: 2\n')
    r = subprocess.run([sys.executable, D + '/drums.py', str(tmp_path / 'g.wav'), '--grid', str(tmp_path / 'grid.txt'), '--song', str(tmp_path / 'd.txt'), '-o', str(tmp_path / 'o.tsv')], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    n = np.loadtxt(tmp_path / 'o.tsv'); at = lambda note: n[n[:, 2] == note, 0]
    assert np.allclose(at(38), [1.5, 2.5, 3.5, 4.5], atol=.03) and np.allclose(at(36), [1, 2, 3, 4], atol=.03)
