# -*- coding: utf-8 -*-
# 블렌더 메시에 pixel3d 와 똑같은 광선을 쏴서 도트로 떨군다. 블렌더 안에서 돈다.
# 칠하기( 다수결 · 색표 · 경계선 )는 pixel3d.shade 를 그대로 쓴다 - 옛 그림과 한 칸도 다른 규칙이 안 섞이게
import math
import re

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

from mesh_rig import BONES, frame_matrix, from_blender, posed_frames
from pixel3d import FAR, PX_X, PX_Y, PX_Z, SUPER, VIEW, ray_origins, shade, yaw_matrix

def dir_yaws(count):
    # 0 번 = 월드 -45 도 ( 화면 오른쪽 ), 시계 방향. bake.py 의 8 방향과 같은 시작점에 칸만 잘게
    return [-45.0 + 360.0 / count * i for i in range(count)]


def base_name(name):
    return re.sub(r'\.\d+$', '', name)


def apply_rig_pose(rig, frames):
    # 뼈마다 원하는 절대 자리를 행렬로 박는다. 부모의 원하는 자리 기준으로 풀어서 갱신을 한 번만 한다
    poses = {}
    for name, parent in BONES:
        bone = rig.data.bones[name]
        rest = np.array(bone.matrix_local)
        pose = frame_matrix(*frames[name])
        if name == 'root':
            pose = rest
        poses[name] = pose
        if parent is None:
            basis = np.linalg.inv(rest) @ pose
        else:
            parent_rest = np.array(rig.data.bones[parent].matrix_local)
            basis = np.linalg.inv(rest) @ parent_rest @ np.linalg.inv(poses[parent]) @ pose
        rig.pose.bones[name].matrix_basis = Matrix(basis.tolist())
    bpy.context.view_layer.update()


def gather(rig, depsgraph, palette, swap):
    verts = []
    tris = []
    corner = []
    mats = []
    prios = []
    offset = 0
    for obj in rig.children:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        mw = np.array(ev.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        count = len(me.loop_triangles)
        tri = np.empty(count * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('vertices', tri)
        loops = np.empty(count * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('loops', loops)
        mi = np.empty(count, dtype=np.int64)
        me.loop_triangles.foreach_get('material_index', mi)
        cn = np.empty(len(me.loops) * 3)
        me.corner_normals.foreach_get('vector', cn)
        cn = cn.reshape(-1, 3) @ mw[:3, :3].T

        slot_index = []
        slot_prio = []
        for slot in obj.material_slots:
            name = base_name(slot.material.name)
            name = swap.get(name, name)
            slot_index.append(palette.index(name))
            slot_prio.append(int(slot.material.get('priority', 0)))
        verts.append(co)
        tris.append(tri.reshape(-1, 3) + offset)
        corner.append(cn[loops].reshape(-1, 3, 3))
        mats.append(np.array(slot_index)[mi])
        prios.append(np.array(slot_prio)[mi])
        offset += n
        ev.to_mesh_clear()
    return np.concatenate(verts), np.concatenate(tris), np.concatenate(corner), np.concatenate(mats), np.concatenate(prios)


def decal_points(rig, depsgraph):
    out = []
    for obj in rig.children:
        if obj.type != 'EMPTY' or 'decal_color' not in obj:
            continue
        ev = obj.evaluated_get(depsgraph)
        p = np.array(ev.matrix_world.translation)
        out.append((from_blender(p), tuple(int(c) for c in obj['decal_color'])))
    return out


def to_local_blender(world_points, yaw_deg):
    # 게임 화면 기준 점 -> 캐릭터 기준( 방향 회전을 되돌림 ) -> 블렌더 좌표
    local = world_points @ yaw_matrix(-yaw_deg).T
    return np.stack([-local[:, 1], -local[:, 0], local[:, 2]], axis=1)


def to_world(blender_points, yaw_deg):
    local = np.stack([-blender_points[:, 1], -blender_points[:, 0], blender_points[:, 2]], axis=1)
    return local @ yaw_matrix(yaw_deg).T


def trace_dir(bvh, verts, tris, corner, mats, prios, yaw_deg, canvas, scale):
    width, height, anchor_x, anchor_y = canvas
    sw = width * SUPER
    sh = height * SUPER

    # 몸이 화면에 걸치는 상자 안에서만 쏜다
    world = to_world(verts, yaw_deg)
    sx = (world[:, 0] - world[:, 1]) * PX_X * scale + anchor_x
    sy = ((world[:, 0] + world[:, 1]) * PX_Y - world[:, 2] * PX_Z) * scale + anchor_y
    x0 = max(int(math.floor(sx.min() * SUPER)) - 1, 0)
    x1 = min(int(math.ceil(sx.max() * SUPER)) + 1, sw)
    y0 = max(int(math.floor(sy.min() * SUPER)) - 1, 0)
    y1 = min(int(math.ceil(sy.max() * SUPER)) + 1, sh)

    origins = ray_origins(width, height, anchor_x, anchor_y, SUPER, scale)
    grid = np.arange(sw * sh).reshape(sh, sw)[y0:y1, x0:x1].ravel()
    local_origins = to_local_blender(origins[grid], yaw_deg)
    ray_dir = to_local_blender((-VIEW)[None, :], yaw_deg)[0]
    ray_dir_t = tuple(ray_dir)

    hit_grid = []
    hit_loc = []
    hit_tri = []
    hit_dist = []
    for k, o in enumerate(local_origins.tolist()):
        loc, nor, index, dist = bvh.ray_cast(o, ray_dir_t, FAR)
        if loc is None:
            continue
        hit_grid.append(grid[k])
        hit_loc.append(loc)
        hit_tri.append(index)
        hit_dist.append(dist)

    depth = np.full(sw * sh, np.inf)
    if len(hit_grid) == 0:
        return depth, np.zeros(0, dtype=int), np.zeros(0, dtype=int), np.zeros(0, dtype=int), np.zeros((0, 3)), np.zeros((0, 3))

    hit_ids = np.array(hit_grid)
    loc = np.array([tuple(v) for v in hit_loc])
    tri_ids = np.array(hit_tri)
    depth[hit_ids] = np.array(hit_dist)

    # 매끈한 법선. 맞은 삼각형 꼭짓점 법선을 무게중심 비율로 섞는다
    a = verts[tris[tri_ids, 0]]
    b = verts[tris[tri_ids, 1]]
    c = verts[tris[tri_ids, 2]]
    v0 = b - a
    v1 = c - a
    v2 = loc - a
    d00 = np.sum(v0 * v0, axis=1)
    d01 = np.sum(v0 * v1, axis=1)
    d11 = np.sum(v1 * v1, axis=1)
    d20 = np.sum(v2 * v0, axis=1)
    d21 = np.sum(v2 * v1, axis=1)
    denom = np.maximum(d00 * d11 - d01 * d01, 1e-12)
    wv = (d11 * d20 - d01 * d21) / denom
    ww = (d00 * d21 - d01 * d20) / denom
    wu = 1.0 - wv - ww
    cn = corner[tri_ids]
    smooth = cn[:, 0] * wu[:, None] + cn[:, 1] * wv[:, None] + cn[:, 2] * ww[:, None]
    smooth = smooth / np.maximum(np.linalg.norm(smooth, axis=1, keepdims=True), 1e-9)
    face = np.cross(v0, v1)

    # 열린 면( 망토 · 두건 안 )의 뒷면을 맞으면 법선을 눈 쪽으로 뒤집는다
    back = np.sum(face * ray_dir[None, :], axis=1) > 0.0
    smooth[back] = -smooth[back]

    points = to_world(loc, yaw_deg)
    norm = to_world(smooth, yaw_deg)
    return depth, hit_ids, mats[tri_ids], prios[tri_ids], points, norm


def render_pose(rig, p, body, palette_materials, swap_table, canvas, scale, yaws, cape=None):
    frames = posed_frames(p, body, cape)
    apply_rig_pose(rig, frames)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    swap = {}
    glow = float(p.get('glow', 0.0))
    if glow > 1.5:
        swap = swap_table.get(2, {})
    elif glow > 0.5:
        swap = swap_table.get(1, {})
    palette = list(palette_materials.keys())
    verts, tris, corner, mats, prios = gather(rig, depsgraph, palette, swap)
    bvh = BVHTree.FromPolygons(verts.tolist(), tris.tolist(), all_triangles=True)
    decals = decal_points(rig, depsgraph)

    width, height, anchor_x, anchor_y = canvas
    images = []
    for yaw in yaws:
        depth, hit_ids, m_ids, prio, points, norm = trace_dir(bvh, verts, tris, corner, mats, prios, yaw, canvas, scale)
        world_decals = [(to_world(pt[None, :], yaw)[0], color) for pt, color in decals]
        img = shade(palette_materials, width, height, anchor_x, anchor_y, depth, hit_ids, m_ids, prio, points, norm,
                    world_decals, None, None, scale, True)
        images.append(img)
    return images
