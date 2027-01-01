# /// script
# requires-python = ">=3.10"
# ///
"""Когда поётся каждая строка: слова со временем от Deepgram, сопоставленные с текстом песни из базы chords-data.

  python3 lyrics.py <mic.wav> "Гражданская Оборона - Туман" [-o lines.tsv] [--words words.json] [--dry-run]

Наружу уходит только дорожка голоса (моно 16 кГц), без имени файла и текста, с mip_opt_out (не для обучения моделей).
Ключ - DEEPGRAM_API_KEY в окружении или .env в корне репозитория; DEEPGRAM_KEY_FILE там же - путь к чужому .env с этим ключом. Ответ кэшируется в ~/.cache/reaper-song/stt по содержимому
файла: повторный запуск ничего не отправляет. --words - взять слова из файла ([{word, start, end}, ...]) вместо Deepgram.
Печатает строки текста по куплетам: время, сколько слов узнано; "~" - время прикинуто по соседям. Ниже - спетое, чего в тексте нет
(повтор припева, распевка). Точность - до слога, для формы (где куплет, припев, бэк); на долю такта не годится.
"""
import argparse, difflib, hashlib, json, os, re, subprocess, sys, urllib.error, urllib.parse, urllib.request
from chordsheet import chord, load

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
CACHE = os.path.expanduser('~/.cache/reaper-song/stt')
norm = lambda w: re.sub(r'[^а-яa-z0-9]', '', w.lower().replace('ё', 'е'))
mmss = lambda t: f'{int(t // 60)}:{t % 60:04.1f}'


def dotenv(path, name):
    """значение из .env без кавычек и хвостового комментария"""
    path = os.path.expanduser(path)
    if os.path.exists(path):
        for l in open(path, encoding='utf-8'):
            if l.startswith(name + '='):
                return re.sub(r'\s+#.*', '', l.split('=', 1)[1]).strip().strip('"\'')
    return ''


def key():
    env = os.path.join(ROOT, '.env'); name = 'DEEPGRAM_API_KEY'; other = os.environ.get('DEEPGRAM_KEY_FILE') or dotenv(env, 'DEEPGRAM_KEY_FILE')
    k = os.environ.get(name) or dotenv(env, name) or (dotenv(other, name) if other else '')
    if not k:
        sys.exit('нет DEEPGRAM_API_KEY: ни в окружении, ни в .env, ни в файле DEEPGRAM_KEY_FILE')
    return k


def transcribe(wav, lang='ru', model='nova-3', dry=False):
    audio = subprocess.run(['ffmpeg', '-v', 'error', '-i', wav, '-ac', '1', '-ar', '16000', '-map_metadata', '-1', '-fflags', '+bitexact', '-f', 'flac', '-'],
                           capture_output=True, check=True).stdout
    path = os.path.join(CACHE, hashlib.sha1(audio + f'{model}/{lang}'.encode()).hexdigest()[:16] + '.json')
    if not os.path.exists(path):
        url = 'https://api.deepgram.com/v1/listen?' + urllib.parse.urlencode({'model': model, 'language': lang, 'mip_opt_out': 'true', 'filler_words': 'false'})
        if dry:
            print(f'отправилось бы {len(audio) / 1e6:.1f} МБ на {url}'); sys.exit()
        req = urllib.request.Request(url, audio, {'Authorization': 'Token ' + key(), 'Content-Type': 'audio/flac', 'User-Agent': 'python'})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=300))
        except urllib.error.HTTPError as e:
            sys.exit(f'Deepgram ответил {e.code}: {e.read().decode(errors="replace")[:300]}')
        os.makedirs(CACHE, exist_ok=True); json.dump(r, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    elif dry:
        print('уже в кэше:', path); sys.exit()
    return json.load(open(path, encoding='utf-8'))['results']['channels'][0]['alternatives'][0]['words']


def lines(text):
    """текст песни -> [(номер куплета, строка)], без строк с аккордами и пометок в скобках"""
    out, part, gap = [], 0, True
    for l in text.splitlines():
        ws = re.sub(r'\([^)]*\)', ' ', l).split()
        if not ws:
            gap = gap or not l.strip(); continue
        if all(chord(re.split(r'[/(]', w)[0]) or not norm(w) for w in ws):
            continue
        if re.match(r'\s*["«\[]?(вступление|куплет|припев|проигрыш|эпилог|кода|бридж)\W*(\d\W*)?(:|\]|$)', l, re.I) or re.search(r'--|[xх\d]{4,}', l) \
                or len(re.findall('[а-яё]', l, re.I)) < len(re.findall('[a-z0-9#]', l, re.I)):
            continue        # пометка части, табулатура, аппликатура
        part += gap; gap = False; out.append((part, ' '.join(ws)))
    return out


def like(a, b):
    return 1. if a == b else difflib.SequenceMatcher(None, a, b, False).ratio()


def align(sung, text, gap=.4):
    """слова распознанные и слова текста по порядку -> [индекс распознанного или None] для каждого слова текста"""
    n, m = len(sung), len(text); S = [[0.] * (m + 1) for _ in range(n + 1)]; B = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if not i or not j:
                S[i][j] = -gap * (i * .25 + j); B[i][j] = 1 if i else 2; continue
            s = like(sung[i - 1], text[j - 1]); c = ((S[i - 1][j - 1] + (2 * s - .9 if s > .5 else -1), 0), (S[i - 1][j] - gap * .25, 1), (S[i][j - 1] - gap, 2))
            S[i][j], B[i][j] = max(c, key=lambda x: x[0])
    out = [None] * m; i, j = n, m
    while i or j:
        if i and j and B[i][j] == 0:
            i -= 1; j -= 1; out[j] = i if like(sung[i], text[j]) > .5 else None
        elif i and (B[i][j] == 1 or not j):
            i -= 1
        else:
            j -= 1
    return out


def place(words, text):
    """-> [(куплет, строка, начало, конец, узнано слов, всего)], [(начало, конец, слова)] вне текста; начало None - не найдено"""
    ls = lines(text); flat = [(k, norm(w)) for k, (_, l) in enumerate(ls) for w in l.split() if norm(w)]
    sung = [norm(w['word']) for w in words]; hit = align(sung, [w for _, w in flat]); rows = []
    for k, (p, l) in enumerate(ls):
        mine = [hit[i] for i, (q, _) in enumerate(flat) if q == k]; h = [i for i in mine if i is not None]
        rows.append((p, l, words[h[0]]['start'] if h else None, words[h[-1]]['end'] if h else None, len(h), len(mine)))
    used = {i for i in hit if i is not None}; rest, cur = [], []
    for i, w in enumerate(words):
        if i in used or (cur and w['start'] - cur[-1]['end'] > 3):
            if len(cur) > 2: rest.append((cur[0]['start'], cur[-1]['end'], ' '.join(x['word'] for x in cur)))
            cur = []
        if i not in used: cur.append(w)
    if len(cur) > 2: rest.append((cur[0]['start'], cur[-1]['end'], ' '.join(x['word'] for x in cur)))
    return rows, rest


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ap.add_argument('wav'); ap.add_argument('song'); ap.add_argument('-o'); ap.add_argument('--words'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    d = load(); d = d if isinstance(d, list) else d.get('songs', list(d.values())); want = [norm(w) for w in a.song.split() if norm(w)]
    song = [x for x in d if all(w in norm(x['title']) for w in want)]
    if not song: sys.exit('песни нет в базе: ' + a.song)
    words = json.load(open(a.words, encoding='utf-8')) if a.words else transcribe(a.wav, dry=a.dry_run)
    rows, rest = place(words, song[0]['text']); last = None; known = sum(r[4] for r in rows); total = sum(r[5] for r in rows)
    print(f'{song[0]["title"]}\nраспознано слов {len(words)}, узнано в тексте {known} из {total} ({known / max(1, total):.0%})')
    for p, l, s, e, h, n in rows:
        if p != last: print(f'-- {p}')
        last = p; print(f'  {mmss(s) + "-" + mmss(e) if s is not None else "  ~  не найдено":13} {h}/{n}  {l}')
    for s, e, w in rest: print(f'  вне текста {mmss(s)}-{mmss(e)}: {w}')
    if a.o:
        open(a.o, 'w', encoding='utf-8').writelines(f'{s:.2f}\t{e:.2f}\t{p}\t{h}/{n}\t{l}\n' for p, l, s, e, h, n in rows if s is not None)


if __name__ == '__main__':
    main()
