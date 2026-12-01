# -*- coding: utf-8 -*-
# 개척대 검사를 블렌더에 세운다. 뼈대 + 부품 메시 + 재질 + 장식점.
# 블렌더 안에서 돈다: blender --background --python build_player.py -- 저장할.blend
import importlib
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
for path in (ART, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import mesh_rig
import meshkit
import player_look

for module in (mesh_rig, meshkit, player_look):
    importlib.reload(module)

from mesh_rig import BONES, rest_frames, to_blender
from meshkit import Part, build_object, ellipsoid, loft, make_material, prism, sheet
from pixel3d import normalize

BODY = player_look.BODY
REST = rest_frames(BODY)


def vec(*v):
    return np.array(v, dtype=float)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp01(t):
    return min(max(t, 0.0), 1.0)


def blend(a, b, t):
    t = clamp01(t)
    return {a: 1.0 - t, b: t}


# ------------------------------------------------------------ 바탕

def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials):
        for block in list(coll):
            if block.users == 0:
                coll.remove(block)


def make_materials():
    out = {}
    priority = {'blade': 2, 'grip': 1, 'gold': 1}
    for name, mat in player_look.MATERIALS.items():
        if name.startswith('blade_'):
            continue
        mid = mat.ramp[len(mat.ramp) // 2]
        out[name] = make_material(name, mid, priority.get(name, 0))
    return out


def make_armature():
    data = bpy.data.armatures.new('player_rig')
    rig = bpy.data.objects.new('player_rig', data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name, parent in BONES:
        head, tail, zref = REST[name]
        eb = data.edit_bones.new(name)
        eb.head = tuple(to_blender(head))
        eb.tail = tuple(to_blender(tail))
        eb.align_roll(tuple(to_blender(zref)))
        if parent is not None:
            eb.parent = data.edit_bones[parent]
        eb.use_connect = False
        eb.use_deform = name != 'root'
    bpy.ops.object.mode_set(mode='OBJECT')
    data.display_type = 'STICK'
    rig.show_in_front = True
    return rig


# ------------------------------------------------------------ 가중치

def torso_weights(z):
    if z < 0.84:
        return {'hips': 1.0}
    if z < 0.98:
        return blend('hips', 'spine', (z - 0.84) / 0.14)
    if z < 1.06:
        return {'spine': 1.0}
    if z < 1.18:
        return blend('spine', 'chest', (z - 1.06) / 0.12)
    if z < 1.33:
        return {'chest': 1.0}
    return blend('chest', 'head', (z - 1.33) / 0.1)


# 몸통 단면 ( 높이, 앞 반지름, 옆 반지름, 앞뒤 중심, 재질 )
TORSO = [
    (0.70, 0.095, 0.13, 0.0, 'cloth'),
    (0.78, 0.125, 0.165, -0.005, 'cloth'),
    (0.86, 0.122, 0.158, 0.0, 'cloth'),
    (0.92, 0.118, 0.152, 0.0, 'leather'),
    (1.02, 0.128, 0.165, 0.005, 'leather'),
    (1.12, 0.145, 0.192, 0.012, 'leather'),
    (1.20, 0.15, 0.205, 0.012, 'leather'),
    (1.27, 0.13, 0.195, 0.0, 'leather'),
    (1.33, 0.075, 0.08, 0.0, 'cloth'),
    (1.42, 0.06, 0.06, 0.0, 'skin'),
]


def torso_section(z):
    for a, b in zip(TORSO, TORSO[1:]):
        if a[0] <= z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return lerp(a[1], b[1], t), lerp(a[2], b[2], t), lerp(a[3], b[3], t)
    return TORSO[-1][1], TORSO[-1][2], TORSO[-1][3]


def surface_x(z, y):
    # 몸통 앞면 x ( 가슴띠를 몸에 붙이려고 )
    rf, rs, xc = torso_section(z)
    k = clamp01(1.0 - (y / rs) ** 2)
    return xc + rf * math.sqrt(k)


# ------------------------------------------------------------ 부품

def build_torso(parts):
    p = Part('torso')
    rings = []
    for z, rf, rs, xc, mat in TORSO:
        rings.append((vec(xc, 0.0, z), rf, rs, mat, torso_weights(z)))
    loft(p, rings, 16, vec(1.0, 0.0, 0.0))
    parts.append(p)

    # 허리띠
    belt = Part('belt')
    z0 = 0.90
    rf, rs, xc = torso_section(z0)
    seg_major = 24
    seg_minor = 6
    ids = []
    for i in range(seg_major):
        a = 2.0 * math.pi * i / seg_major
        center = vec(xc + (rf + 0.008) * math.cos(a), (rs + 0.008) * math.sin(a), z0)
        out_dir = normalize(vec(math.cos(a) / rf, math.sin(a) / rs, 0.0))
        row = []
        for k in range(seg_minor):
            b = 2.0 * math.pi * k / seg_minor
            q = center + out_dir * math.cos(b) * 0.018 + vec(0.0, 0.0, 1.0) * math.sin(b) * 0.03
            row.append(belt.add_vert(q, torso_weights(z0)))
        ids.append(row)
    for i in range(seg_major):
        i1 = (i + 1) % seg_major
        for k in range(seg_minor):
            k1 = (k + 1) % seg_minor
            belt.add_face([ids[i][k], ids[i1][k], ids[i1][k1], ids[i][k1]], 'strap')
    parts.append(belt)

    # 가슴띠 ( 오른어깨에서 왼허리로 )
    strap = Part('chest_strap')
    rings = []
    for i in range(7):
        u = i / 6.0
        y = lerp(0.15, -0.15, u)
        z = lerp(1.25, 0.93, u)
        rings.append((vec(surface_x(z, y) + 0.012, y, z), 0.016, 0.022, 'strap', torso_weights(z)))
    loft(strap, rings, 6, vec(1.0, 0.0, 0.0))
    parts.append(strap)


def skirt_weights(point, level):
    hips = [1.0, 0.55, 0.22][level]
    right = clamp01(0.5 + point[1] / 0.3)
    rest = 1.0 - hips
    return {'hips': hips, 'thigh.R': rest * right, 'thigh.L': rest * (1.0 - right)}


def build_skirt(parts):
    # 갑옷 자락 네 쪽. 사이가 벌어져 있어 다리가 앞뒤로 나가도 자락이 같이 갈라진다
    p = Part('skirt')
    levels = [(0.93, 0.135, 0.168), (0.77, 0.158, 0.2), (0.60, 0.176, 0.222)]
    flaps = [(0.0, 40.0), (90.0, 30.0), (180.0, 40.0), (270.0, 30.0)]
    for center, half in flaps:
        rows = []
        for level, (z, rf, rs) in enumerate(levels):
            row = []
            for i in range(5):
                a = math.radians(center - half + 2.0 * half * i / 4.0)
                q = vec(rf * math.cos(a), rs * math.sin(a), z)
                if level == 2:
                    q[2] += 0.02 * (i % 2)  # 자락 끝 들쭉날쭉
                row.append((q, skirt_weights(q, level)))
            rows.append(row)
        sheet(p, rows, 'leather')
    parts.append(p)


def build_legs(parts):
    for side in ('R', 'L'):
        hip, knee, _ = REST['thigh.' + side]
        ankle = REST['shin.' + side][1]
        down = normalize(ankle - hip)
        thigh = 'thigh.' + side
        shin = 'shin.' + side
        foot = 'foot.' + side
        # ( 엉덩이에서 거리, 앞 반지름, 옆 반지름, 재질, 가중치 )
        spec = [
            (-0.08, 0.095, 0.095, 'cloth', {'hips': 0.5, thigh: 0.5}),
            (0.0, 0.094, 0.094, 'cloth', {'hips': 0.25, thigh: 0.75}),
            (0.15, 0.09, 0.09, 'cloth', {thigh: 1.0}),
            (0.30, 0.078, 0.08, 'cloth', {thigh: 1.0}),
            (0.42, 0.07, 0.072, 'cloth', {thigh: 0.5, shin: 0.5}),
            (0.49, 0.064, 0.066, 'boot', {shin: 1.0}),
            (0.50, 0.088, 0.088, 'boot', {shin: 1.0}),  # 장화 윗단
            (0.56, 0.086, 0.086, 'boot', {shin: 1.0}),
            (0.57, 0.076, 0.078, 'boot', {shin: 1.0}),
            (0.72, 0.064, 0.066, 'boot', {shin: 1.0}),
            (0.84, 0.062, 0.066, 'boot', {shin: 0.5, foot: 0.5}),
        ]
        p = Part('leg.' + side)
        rings = [(hip + down * s, rf, rs, mat, w) for s, rf, rs, mat, w in spec]
        loft(p, rings, 12, vec(1.0, 0.0, 0.0))
        parts.append(p)

        # 발. 뒤꿈치에서 발끝으로 납작하게
        f = Part('boot.' + side)
        fwd = vec(1.0, 0.0, 0.0)
        up = vec(0.0, 0.0, 1.0)
        rings = [
            (ankle - fwd * 0.07 - up * 0.03, 0.045, 0.055, 'boot', {foot: 0.7, shin: 0.3}),
            (ankle + fwd * 0.0 - up * 0.02, 0.065, 0.068, 'boot', {foot: 1.0}),
            (ankle + fwd * 0.10 - up * 0.045, 0.045, 0.064, 'boot', {foot: 1.0}),
            (ankle + fwd * 0.17 - up * 0.055, 0.03, 0.045, 'boot', {foot: 1.0}),
        ]
        loft(f, rings, 10, up)
        parts.append(f)


def build_arms(parts):
    for side, armor in (('R', 'steel'), ('L', 'leather')):
        shoulder, elbow, _ = REST['upper_arm.' + side]
        hand = REST['forearm.' + side][1]
        upper = 'upper_arm.' + side
        fore = 'forearm.' + side
        hand_bone = 'hand.' + side
        d_up = normalize(elbow - shoulder)
        d_fore = normalize(hand - elbow)
        rings = [
            (shoulder - d_up * 0.04, 0.07, 0.07, 'cloth', {'chest': 0.5, upper: 0.5}),
            (shoulder + d_up * 0.05, 0.068, 0.068, 'cloth', {'chest': 0.1, upper: 0.9}),
            (shoulder + d_up * 0.18, 0.06, 0.062, 'cloth', {upper: 1.0}),
            (elbow, 0.055, 0.056, 'cloth', {upper: 0.5, fore: 0.5}),
            (elbow + d_fore * 0.04, 0.054, 0.055, 'leather', {fore: 1.0}),
            (elbow + d_fore * 0.06, 0.062, 0.064, 'leather', {fore: 1.0}),  # 팔토시
            (elbow + d_fore * 0.20, 0.058, 0.06, 'leather', {fore: 1.0}),
            (hand - d_fore * 0.02, 0.048, 0.05, 'leather', {fore: 0.6, hand_bone: 0.4}),
        ]
        p = Part('arm.' + side)
        loft(p, rings, 10, vec(1.0, 0.0, 0.0))
        parts.append(p)

        g = Part('glove.' + side)
        ellipsoid(g, hand + d_fore * 0.025, (0.05, 0.05, 0.055), np.eye(3), 'strap', {hand_bone: 1.0}, 10, 6)
        parts.append(g)

        # 어깨받이. 칼 쪽은 쇠, 반대쪽은 가죽
        pad = Part('pauldron.' + side)
        sign = 1.0
        if side == 'L':
            sign = -1.0
        radii = (0.112, 0.105, 0.085)
        if side == 'L':
            radii = (0.096, 0.088, 0.07)
        ellipsoid(pad, shoulder + vec(0.0, 0.035 * sign, 0.035), radii, np.eye(3), armor, {'chest': 0.4, upper: 0.6}, 14, 8,
                  keep=lambda d: d[2] > -0.3)
        parts.append(pad)


def mantle_weights(point, level):
    side = abs(point[1])
    arm = clamp01((side - 0.16) / 0.12) * 0.45 * (level / 3.0)
    if arm <= 0.0:
        return {'chest': 1.0}
    bone = 'upper_arm.R'
    if point[1] < 0.0:
        bone = 'upper_arm.L'
    return {'chest': 1.0 - arm, bone: arm}


def build_head(parts):
    neck = REST['head'][0]
    head_c = neck + vec(0.0, 0.0, BODY['head_r'] * 0.95)
    face_c = head_c + vec(0.075, 0.0, -0.035)
    face_r = (0.13, 0.125, 0.135)

    face = Part('face')
    ellipsoid(face, face_c, face_r, np.eye(3), 'skin', {'head': 1.0}, 14, 10)
    parts.append(face)

    def opening(d):
        # 얼굴 구멍. 앞을 보는 면 중 턱부터 이마까지
        return (d[0] > 0.42 and -0.85 < d[2] < 0.6) == False

    hood = Part('hood')
    hood_c = head_c + vec(-0.03, 0.0, 0.02)
    ellipsoid(hood, hood_c, (0.218, 0.208, 0.222), np.eye(3), 'cloak', {'head': 1.0}, 18, 12, keep=opening)
    parts.append(hood)
    inner = Part('hood_inner')
    ellipsoid(inner, hood_c, (0.2, 0.19, 0.205), np.eye(3), 'hood_in', {'head': 1.0}, 18, 12, keep=opening)
    parts.append(inner)

    # 두건 끝. 뒤로 처진 고깔
    tip = Part('hood_tip')
    rings = [
        (head_c + vec(-0.14, 0.0, 0.10), 0.09, 0.1, 'cloak', {'head': 1.0}),
        (head_c + vec(-0.25, 0.0, 0.03), 0.055, 0.06, 'cloak', {'head': 1.0}),
        (head_c + vec(-0.32, 0.0, -0.09), 0.02, 0.022, 'cloak', {'head': 1.0}),
    ]
    loft(tip, rings, 10, vec(0.0, 0.0, 1.0))
    parts.append(tip)

    # 어깨 망토. 두건 밑에서 어깨와 등을 덮고, 앞은 짧게 걷어 가슴 갑옷이 보이게
    mantle = Part('mantle')
    mantle.closed = False
    levels = [(1.40, 0.09, 0.095, 0.0), (1.33, 0.155, 0.2, 0.04), (1.23, 0.2, 0.27, 0.12), (1.14, 0.212, 0.29, 0.2)]
    seg = 24
    ids = []
    for level, (z, rf, rs, lift) in enumerate(levels):
        row = []
        for k in range(seg):
            a = 2.0 * math.pi * k / seg
            front = max(math.cos(a), 0.0) ** 1.5
            q = vec(-0.01 + rf * math.cos(a), rs * math.sin(a), z + lift * front)
            row.append(mantle.add_vert(q, mantle_weights(q, level)))
        ids.append(row)
    for level in range(len(levels) - 1):
        for k in range(seg):
            k1 = (k + 1) % seg
            mantle.add_face([ids[level][k], ids[level][k1], ids[level + 1][k1], ids[level + 1][k]], 'cloak')
    parts.append(mantle)

    eyes = []
    for sign in (1.0, -1.0):
        d = normalize(vec(1.0, 0.42 * sign, 0.02))
        k = 1.0 / math.sqrt(float(np.sum((d / np.array(face_r)) ** 2)))
        eyes.append(face_c + d * k)
    return eyes


def cape_weights(dist):
    if dist < 0.1:
        return blend('chest', 'cape.1', dist / 0.1)
    if dist < 0.3:
        return {'cape.1': 1.0}
    if dist < 0.42:
        return blend('cape.1', 'cape.2', (dist - 0.3) / 0.12)
    return {'cape.2': 1.0}


def build_cape(parts):
    top, mid, _ = REST['cape.1']
    low = REST['cape.2'][1]
    len1 = float(np.linalg.norm(mid - top))
    len2 = float(np.linalg.norm(low - mid))
    total = len1 + len2
    rows = []
    row_count = 8
    col_count = 11
    for j in range(row_count):
        v = j / (row_count - 1)
        dist = v * total
        if dist <= len1:
            base = top + (mid - top) * (dist / len1)
        else:
            base = mid + (low - mid) * ((dist - len1) / len2)
        half = lerp(0.17, 0.25, v)
        row = []
        for i in range(col_count):
            u = -1.0 + 2.0 * i / (col_count - 1)
            # 위쪽 양끝은 어깨를 감싸 앞으로, 아래로 갈수록 주름이 깊어진다
            x = base[0] - 0.03 * (1.0 - u * u) + 0.07 * u * u * (1.0 - v) ** 2
            x += 0.02 * math.sin(u * math.pi * 2.5) * v
            z = base[2]
            if j == row_count - 1:
                z += 0.035 * (i % 2)
            q = vec(x, half * u, z)
            row.append((q, cape_weights(dist)))
        rows.append(row)
    p = Part('cape')
    sheet(p, rows, 'cloak')
    parts.append(p)


def build_sword(parts):
    hand = REST['forearm.R'][1]
    u = vec(1.0, 0.0, 0.0)
    w = vec(0.0, 1.0, 0.0)
    n = vec(0.0, 0.0, 1.0)
    weights = {'sword': 1.0}

    grip = Part('sword_grip')
    rings = [(hand - u * 0.07, 0.024, 0.024, 'grip', weights), (hand + u * 0.075, 0.024, 0.024, 'grip', weights)]
    loft(grip, rings, 6, n)
    ellipsoid(grip, hand - u * 0.09, (0.034, 0.034, 0.034), np.eye(3), 'gold', weights, 8, 5)
    parts.append(grip)

    guard = Part('sword_guard')
    outline = [(0.075, -0.1), (0.1, -0.11), (0.1, 0.11), (0.075, 0.1)]
    prism(guard, hand, outline, u, w, n, 0.04, 'gold', weights)
    parts.append(guard)

    blade = Part('sword_blade')
    # 외날. 등은 곧고 날 쪽이 칼끝으로 휘어 들어간다
    outline = [(0.10, -0.028), (0.66, -0.028), (0.83, 0.016), (0.76, 0.034), (0.60, 0.040), (0.10, 0.042)]
    prism(blade, hand, outline, u, w, n, 0.02, 'blade', weights)
    parts.append(blade)


def add_decal(rig, name, bone, point, color):
    empty = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(empty)
    empty.empty_display_size = 0.02
    empty.parent = rig
    empty.parent_type = 'BONE'
    empty.parent_bone = bone
    pb = rig.data.bones[bone]
    world = np.array(to_blender(point))
    rest = np.array(pb.matrix_local)
    # 뼈 부모는 꼬리 끝 기준이라 뼈 길이만큼 빼고 넣는다
    local = np.linalg.inv(rest) @ np.append(world, 1.0)
    local[1] -= pb.length
    empty.location = tuple(local[:3])
    empty['decal_color'] = list(color)
    return empty


def main(save_path=None):
    if bpy.context.object is not None and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    clear_scene()
    materials = make_materials()
    rig = make_armature()

    parts = []
    build_torso(parts)
    build_skirt(parts)
    build_legs(parts)
    build_arms(parts)
    eyes = build_head(parts)
    build_cape(parts)
    build_sword(parts)
    for part in parts:
        build_object(part, rig, materials)

    add_decal(rig, 'decal_eye.R', 'head', eyes[0], player_look.EYE)
    add_decal(rig, 'decal_eye.L', 'head', eyes[1], player_look.EYE)
    belt_z = 0.90
    rf, rs, xc = torso_section(belt_z)
    add_decal(rig, 'decal_buckle', 'spine', vec(xc + rf + 0.03, 0.0, belt_z), (234, 196, 96))

    if save_path:
        bpy.ops.wm.save_as_mainfile(filepath=save_path)
    return rig


if __name__ == '__main__':
    argv = sys.argv
    out = None
    if '--' in argv:
        rest_args = argv[argv.index('--') + 1:]
        if rest_args:
            out = rest_args[0]
    main(out)
