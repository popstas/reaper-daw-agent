# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "soundfile", "pyloudnorm", "numba"]
# ///
"""Сырые дорожки проекта во времени таймлайна: айтемы со врезками, обрезкой, фейдами и громкостью - одним wav с позиции 0.

  uv run timeline.py "<папка песни>" <куда> [--tracks guitar,mic] [--rpp имя.rpp]

Для партий (piano.py, bass.py, drums.py, organ.py, backvocal.py), когда на гитаре больше одного айтема: время нот считается по
этим wav, а piano.sh и addtake.sh вызываются с --timeline. Файлы - <куда>/guitar.wav и mic.wav, 48 кГц float.
"""
import argparse, os, sys
import soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze, freezelib


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder'); ap.add_argument('out'); ap.add_argument('--tracks', default='guitar,mic'); ap.add_argument('--rpp')
    a = ap.parse_args()
    path = freezelib.find_rpp(a.folder, a.rpp)
    _, tracks = analyze.parse_rpp(freezelib.read_rpp(path))
    os.makedirs(a.out, exist_ok=True)
    for name in a.tracks.split(','):
        t = next((t for t in tracks if t['name'] == name), None)
        x = analyze.build(t, a.folder) if t else None
        if x is None:
            sys.exit(f'нет айтемов на треке {name}')
        p = os.path.join(a.out, f'{name}.wav')
        sf.write(p, x.astype('float32'), analyze.SR, subtype='FLOAT')
        print(f"{p}: {len(x) / analyze.SR:.2f} с, айтемов {len(t['items'])}")


if __name__ == '__main__':
    main()
