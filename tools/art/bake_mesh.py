# -*- coding: utf-8 -*-
# 블렌더 메시판 캐릭터 시트 굽기. python bake_mesh.py [이름 ...] [--rebuild] [--out 폴더]
# 블렌더를 뒤에서 띄워 그림을 받고, 자르기 · 싣기 · JSON 은 bake.py 와 같은 함수로 한다
import importlib
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

from bake import OUT_DIR, write_sheet

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.join(HERE, 'blender')
BLENDER = r'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'

# 시트 이름 -> ( 모양 모듈, .blend, 세우는 스크립트 )
CHARACTERS = {
    'player': ('player_look', 'player.blend', 'build_player.py'),
}


def run_blender(args):
    result = subprocess.run([BLENDER, '--background', '--factory-startup'] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    for line in result.stdout.splitlines():
        if line.startswith('[ ') or 'Error' in line or 'Traceback' in line:
            print('  ', line)
    if result.returncode != 0:
        print(result.stderr[-3000:])
        raise RuntimeError('blender failed')


def bake(name, rebuild, out_dir):
    begin = time.time()
    look_name, blend_name, build_name = CHARACTERS[name]
    blend_path = os.path.join(BLENDER_DIR, blend_name)
    if rebuild or os.path.exists(blend_path) == False:
        run_blender(['--python', os.path.join(BLENDER_DIR, build_name), '--', blend_path])

    sys.path.insert(0, BLENDER_DIR)
    look = importlib.import_module(look_name)
    with tempfile.TemporaryDirectory() as tmp:
        npz = os.path.join(tmp, name + '.npz')
        run_blender([blend_path, '--python', os.path.join(BLENDER_DIR, 'bake_worker.py'), '--', look_name, npz])
        images = list(np.load(npz)['images'])
    unique_count, shape = write_sheet(name, look, images, out_dir)
    print(name, 'mesh', 'frames', len(images), 'unique', unique_count, 'sheet', shape[1], 'x', shape[0], 'sec', round(time.time() - begin, 1))


def main():
    args = sys.argv[1:]
    rebuild = '--rebuild' in args
    out_dir = OUT_DIR
    if '--out' in args:
        out_dir = args[args.index('--out') + 1]
    names = [a for a in args if a.startswith('--') == False and a != out_dir] or list(CHARACTERS.keys())
    for name in names:
        bake(name, rebuild, out_dir)


if __name__ == '__main__':
    main()
