import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lyrics

TEXT = '''Bm       D             G
Двор, который помнил всех.
         F#m           Bm
Двор, который слышал смех

(Переход в тональность C#m)

D/11       F#m7/11/C#               Bsus4
Перепугано сердце бьётся в горло и грудь'''


def words(s, t0=10.):
    return [{'word': w, 'start': t0 + .5 * i, 'end': t0 + .5 * i + .4} for i, w in enumerate(s.split())]


def test_lines_drop_chords_and_notes():
    assert [(p, l.split()[0]) for p, l in lyrics.lines(TEXT)] == [(1, 'Двор,'), (1, 'Двор,'), (2, 'Перепугано')]


def test_place_survives_mistakes_and_extra_words():
    w = words('двор который помнит всех вор которой слышал смех') + words('на на на на', 20.) + words('перепуганно сердце бьется горло грудь', 30.)
    rows, rest = lyrics.place(w, TEXT)
    assert [round(r[2], 1) for r in rows] == [10.0, 12.0, 30.0]
    assert [(r[0], r[1]) for r in rest] == [(20.0, 21.9)]


def test_missing_line_is_none():
    rows, _ = lyrics.place(words('перепугано сердце бьется в горло и грудь', 50.), TEXT)
    assert rows[0][2] is None and rows[2][2] == 50.0


def test_dotenv_drops_comment(tmp_path):
    f = tmp_path / '.env'; f.write_text('A=1\nK="abc"   # рабочий\n', encoding='utf-8')
    assert lyrics.dotenv(str(f), 'K') == 'abc' and lyrics.dotenv(str(f), 'Z') == ''


def test_tabs_and_labels_are_not_lyrics():
    t = """[Припев]:
"Припев": C#m Emaj7 F# Emaj7
e -0-----------------
G#m - xx4664
Am F C G6 x 2
e 3 3 3 3 3 3
Припев повторяется в голове
Круговороты -ты -ты -ты
Приду ль, блин, в далёкий мой Dublin,"""
    assert [l.split()[0] for _, l in lyrics.lines(t)] == ['Припев', 'Круговороты', 'Приду']
