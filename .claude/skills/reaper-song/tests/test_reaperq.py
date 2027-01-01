import os, subprocess, sys, time
Q = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'reaperq.py')


def run(tmp, sid, pid, *a, bg=False):
    env = dict(os.environ, REAPERQ_DIR=str(tmp), CLAUDE_CODE_SESSION_ID=sid, CLAUDE_PID=str(pid), REAPERQ_POLL='0.05')
    c = [sys.executable, Q, *a]
    return subprocess.Popen(c, env=env, stdout=subprocess.DEVNULL) if bg else subprocess.run(c, env=env, capture_output=True, text=True).returncode


def test_fifo_and_foreign_check(tmp_path):
    p = os.getpid()
    assert run(tmp_path, 'a', p, 'take', 'nb', 'A') == 0
    assert run(tmp_path, 'a', p, 'check', 'nb') == 0 and run(tmp_path, 'b', p, 'check', 'nb') == 1
    assert run(tmp_path, 'b', p, 'release', 'nb') == 1
    b = run(tmp_path, 'b', p, 'take', 'nb', 'B', bg=True); time.sleep(.4)
    c = run(tmp_path, 'c', p, 'take', 'nb', 'C', bg=True); time.sleep(.4)
    assert b.poll() is None and run(tmp_path, 'a', p, 'release', 'nb') == 0
    assert b.wait(5) == 0 and c.poll() is None
    assert run(tmp_path, 'b', p, 'release', 'nb') == 0 and c.wait(5) == 0


def test_dead_holder_and_timeout(tmp_path):
    dead = subprocess.Popen(['true']); dead.wait()
    assert run(tmp_path, 'x', dead.pid, 'take', 'nb', 'X') == 0
    assert run(tmp_path, 'y', os.getpid(), 'take', 'nb', 'Y') == 0
    assert run(tmp_path, 'z', os.getpid(), 'take', 'nb', 'Z', '--timeout', '0.1') == 4


def test_first_jumps_queue(tmp_path):
    p = os.getpid(); assert run(tmp_path, 'a', p, 'take', 'nb', 'A') == 0
    b = run(tmp_path, 'bbb', p, 'take', 'nb', 'B', bg=True); time.sleep(.4)
    c = run(tmp_path, 'ccc', p, 'take', 'nb', 'C', bg=True); time.sleep(.4)
    assert run(tmp_path, 'a', p, 'first', 'nb', 'zzz') == 1 and run(tmp_path, 'a', p, 'first', 'nb', 'ccc') == 0
    assert run(tmp_path, 'a', p, 'release', 'nb') == 0 and c.wait(5) == 0 and b.poll() is None
    assert run(tmp_path, 'ccc', p, 'release', 'nb') == 0 and b.wait(5) == 0
