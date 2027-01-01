#!/usr/bin/env python3
"""Очередь на REAPER, когда песни ведут несколько сессий: REAPER на машине один, вкладка и рендер - общие.

  python3 reaperq.py take nb "Пилот - Двор" [--timeout 7200]   встать в очередь и ждать (в Claude Code - фоном); код 0 - REAPER твой, 4 - таймаут
  python3 reaperq.py release nb                                отдать
  python3 reaperq.py status [nb]                               кто держит, сколько, кто ждёт
  python3 reaperq.py first nb a5d80dee                         пропустить ждущую сессию вперёд (решает head)
  python3 reaperq.py check nb                                  код 1, если держит другая живая сессия (зовёт bridge.sh)

Порядок - кто раньше встал. Владелец - сессия Claude Code (CLAUDE_CODE_SESSION_ID, CLAUDE_PID): умерла - место освобождается само.
Держать, только пока нужен REAPER; анализ, партии и баланс считать без него.
"""
import argparse, fcntl, json, os, sys, time
ROOT = os.environ.get('REAPERQ_DIR') or os.path.expanduser('~/.cache/reaper-song/queue')


def me():
    return os.environ.get('CLAUDE_CODE_SESSION_ID') or f'pid-{os.getppid()}', int(os.environ.get('CLAUDE_PID') or os.getppid())


def alive(pid):
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True


class State:
    """Файл очереди под flock; мёртвые владелец и ждущие выбрасываются при каждом открытии."""
    def __init__(self, target): self.path = os.path.join(ROOT, f'{target}.json')
    def __enter__(self):
        os.makedirs(ROOT, exist_ok=True); self.f = open(self.path, 'a+', encoding='utf-8'); fcntl.flock(self.f, fcntl.LOCK_EX)
        self.f.seek(0); self.d = json.loads(self.f.read() or '{"holder": null, "queue": []}')
        h = self.d['holder']
        if h and not alive(h['pid']): self.d['holder'] = None
        self.d['queue'] = [q for q in self.d['queue'] if alive(q['pid']) and alive(q['wait'])]
        return self.d
    def __exit__(self, *_):
        self.f.seek(0); self.f.truncate(); self.f.write(json.dumps(self.d, ensure_ascii=False)); self.f.flush(); self.f.close()


def take(target, song, timeout):
    sid, pid = me(); t0 = time.time()
    while True:
        with State(target) as d:
            h, q = d['holder'], d['queue']
            if h and h['sid'] == sid: h['song'] = song; return 0
            mine = next((x for x in q if x['sid'] == sid), None)
            if mine: mine['wait'] = os.getpid()
            else: q.append(mine := dict(sid=sid, pid=pid, song=song, wait=os.getpid(), since=time.time()))
            if not h and q[0] is mine:
                q.pop(0); d['holder'] = dict(sid=sid, pid=pid, song=song, since=time.time()); return 0
            if time.time() - t0 > timeout:
                q.remove(mine); return 4
        time.sleep(float(os.environ.get('REAPERQ_POLL', 3)))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['take', 'release', 'status', 'check', 'first'])
    ap.add_argument('target', nargs='?', default='nb'); ap.add_argument('song', nargs='?', default=''); ap.add_argument('--timeout', type=float, default=7200)
    a = ap.parse_args(); sid, _ = me()
    if a.cmd == 'take':
        r = take(a.target, a.song, a.timeout); print('REAPER твой, после работы - release' if r == 0 else 'не дождался очереди'); sys.exit(r)
    with State(a.target) as d:
        h = d['holder']; mins = lambda x: f'{(time.time() - x["since"]) / 60:.0f} мин'
        if a.cmd == 'release':
            if h and h['sid'] != sid: print(f'держит другая сессия: {h["song"]}'); code = 1
            else: d['holder'] = None; print('отдан'); code = 0
        elif a.cmd == 'first':
            m = [q for q in d['queue'] if a.song and q['sid'].startswith(a.song)]; code = int(len(m) != 1)
            if code: print(f'в очереди не одна такая сессия: {a.song or "не указана"}')
            else: d['queue'].remove(m[0]); d['queue'].insert(0, m[0]); print(f'первым: {m[0]["song"]}')
        elif a.cmd == 'check':
            code = int(bool(h and h['sid'] != sid))
            if code: print(f'REAPER на {a.target} держит другая сессия: {h["song"]}, {mins(h)}; встать в очередь - reaperq.py take', file=sys.stderr)
        else:
            code = 0; print(f'{a.target}: ' + (f'{h["song"]} ({h["sid"][:8]}), {mins(h)}' if h else 'свободен'))
            for q in d['queue']: print(f'  ждёт {q["song"]} ({q["sid"][:8]}), {mins(q)}')
    sys.exit(code)


if __name__ == '__main__':
    main()
