# -*- coding: utf-8 -*-
# 블렌더 안에서 시트 한 장 분량을 다 그려 npz 로 넘긴다. bake_mesh.py 가 띄운다.
# blender --background 캐릭터.blend --python bake_worker.py -- 모양모듈 출력.npz
import importlib
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
for path in (ART, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import trace
from mesh_rig import anim_capes


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    look = importlib.import_module(args[0])
    out_path = args[1]
    rig = bpy.data.objects[look.RIG_NAME]

    begin = time.time()
    yaws = trace.dir_yaws(look.DIR_COUNT)
    images = []
    for anim, (fn, times) in look.ANIMS.items():
        capes = anim_capes(look, anim, look.BODY)
        per_time = []
        for t in times:
            per_time.append(trace.render_pose(rig, fn(t), look.BODY, look.MATERIALS, look.GLOW_SWAP, look.CANVAS, look.SCALE, yaws, capes[t]))
        # bake.write_sheet 순서: 동작 -> 방향 -> 시각
        for d in range(look.DIR_COUNT):
            for imgs in per_time:
                images.append(imgs[d])
    np.savez_compressed(out_path, images=np.stack(images))
    print('[ bake_worker - main ] : frames', len(images), 'sec', round(time.time() - begin, 1))


main()
