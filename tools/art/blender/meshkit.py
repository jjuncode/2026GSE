# -*- coding: utf-8 -*-
# 블렌더 안에서 부품 메시를 짜는 도구. 좌표는 pixel3d 기준으로 받아 블렌더로 바꿔 넣는다.
# 부품마다 고리( 단면 )를 쌓고, 고리마다 뼈 가중치를 박아 관절 근처가 부드럽게 휜다
import math

import bmesh
import bpy
import numpy as np

from mesh_rig import to_blender
from pixel3d import normalize


def srgb_to_linear(c):
    c = c / 255.0
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def make_material(name, rgb, priority):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    color = (srgb_to_linear(rgb[0]), srgb_to_linear(rgb[1]), srgb_to_linear(rgb[2]), 1.0)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = 0.8
    mat.diffuse_color = color
    mat['priority'] = int(priority)  # 얇은 것( 칼날 )은 덜 맞아도 남긴다
    return mat


class Part:
    # 부품 하나. 정점 · 면 · 면 재질 · 정점 가중치를 모아 두었다가 한 번에 메시로
    def __init__(self, name):
        self.name = name
        self.verts = []
        self.weights = []
        self.faces = []
        self.face_mats = []
        self.closed = True

    def add_vert(self, p, weights):
        self.verts.append(np.array(p, dtype=float))
        self.weights.append(dict(weights))
        return len(self.verts) - 1

    def add_face(self, ids, material):
        self.faces.append(tuple(ids))
        self.face_mats.append(material)


def ring_frame(tangent, front_ref):
    t = normalize(np.array(tangent, dtype=float))
    f = np.array(front_ref, dtype=float)
    f = f - t * float(np.dot(f, t))
    if np.linalg.norm(f) < 1e-6:
        f = np.cross(t, np.array([0.0, 0.0, 1.0]))
    f = normalize(f)
    s = np.cross(t, f)
    return t, f, s


def loft(part, rings, segments, front_ref, cap_start=True, cap_end=True, angle_weights=None):
    # rings = [ ( 중심, 앞쪽 반지름, 옆쪽 반지름, 재질, 가중치 ) ]. 재질은 그 고리에서 다음 고리까지의 띠
    # angle_weights( 점, 고리 번호 ) -> 가중치 를 주면 고리 안에서도 자리별로 가중치를 다르게( 어깨 망토 )
    centers = [np.array(r[0], dtype=float) for r in rings]
    ids = []
    for i, (center, r_front, r_side, material, weights) in enumerate(rings):
        if i == 0:
            tangent = centers[1] - centers[0]
        elif i == len(rings) - 1:
            tangent = centers[-1] - centers[-2]
        else:
            tangent = centers[i + 1] - centers[i - 1]
        t, f, s = ring_frame(tangent, front_ref)
        row = []
        for k in range(segments):
            a = 2.0 * math.pi * k / segments
            p = centers[i] + f * math.cos(a) * r_front + s * math.sin(a) * r_side
            w = weights
            if angle_weights is not None:
                w = angle_weights(p, i)
            row.append(part.add_vert(p, w))
        ids.append(row)
    for i in range(len(rings) - 1):
        material = rings[i][3]
        for k in range(segments):
            k1 = (k + 1) % segments
            part.add_face([ids[i][k], ids[i][k1], ids[i + 1][k1], ids[i + 1][k]], material)
    if cap_start:
        c = part.add_vert(centers[0], rings[0][4])
        for k in range(segments):
            part.add_face([c, ids[0][(k + 1) % segments], ids[0][k]], rings[0][3])
    if cap_end:
        c = part.add_vert(centers[-1], rings[-1][4])
        for k in range(segments):
            part.add_face([c, ids[-1][k], ids[-1][(k + 1) % segments]], rings[-2][3])
    return ids


def ellipsoid(part, center, radii, rot, material, weights, seg_u=16, seg_v=10, keep=None):
    # keep( 방향 ) 이 거짓인 면은 뺀다 ( 두건 얼굴 구멍 )
    center = np.array(center, dtype=float)
    radii = np.array(radii, dtype=float)
    rot = np.array(rot, dtype=float)
    grid = []
    for j in range(seg_v + 1):
        v = math.pi * j / seg_v
        row = []
        for i in range(seg_u):
            u = 2.0 * math.pi * i / seg_u
            d = np.array([math.sin(v) * math.cos(u), math.sin(v) * math.sin(u), math.cos(v)])
            row.append((d, part.add_vert(center + rot @ (d * radii), weights)))
        grid.append(row)
    for j in range(seg_v):
        for i in range(seg_u):
            i1 = (i + 1) % seg_u
            quad = [grid[j][i], grid[j][i1], grid[j + 1][i1], grid[j + 1][i]]
            if keep is not None:
                mid = normalize(sum(q[0] for q in quad))
                if keep(mid) == False:
                    part.closed = False
                    continue
            part.add_face([q[1] for q in quad], material)


def sheet(part, rows, material):
    # rows = [ [ ( 점, 가중치 ) ... ] ... ] 격자 한 장 ( 망토 )
    part.closed = False
    ids = [[part.add_vert(p, w) for p, w in row] for row in rows]
    for j in range(len(ids) - 1):
        for i in range(len(ids[j]) - 1):
            part.add_face([ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i]], material)


def prism(part, origin, outline, axis_u, axis_v, normal, thickness, material, weights):
    # 평면 윤곽( u, v ) 을 두께만큼 세운다 ( 칼날 · 칼막이 )
    origin = np.array(origin, dtype=float)
    axis_u = np.array(axis_u, dtype=float)
    axis_v = np.array(axis_v, dtype=float)
    normal = np.array(normal, dtype=float)
    top = [part.add_vert(origin + axis_u * u + axis_v * v + normal * thickness * 0.5, weights) for u, v in outline]
    bottom = [part.add_vert(origin + axis_u * u + axis_v * v - normal * thickness * 0.5, weights) for u, v in outline]
    n = len(outline)
    part.add_face(top, material)
    part.add_face(list(reversed(bottom)), material)
    for i in range(n):
        i1 = (i + 1) % n
        part.add_face([top[i], bottom[i], bottom[i1], top[i1]], material)


def build_object(part, armature, materials, smooth=True):
    mesh = bpy.data.meshes.new(part.name)
    obj = bpy.data.objects.new(part.name, mesh)
    bpy.context.scene.collection.objects.link(obj)

    names = []
    for m in part.face_mats:
        if m not in names:
            names.append(m)
    for m in names:
        mesh.materials.append(materials[m])

    bm = bmesh.new()
    deform = bm.verts.layers.deform.verify()
    groups = {}
    for p, w in zip(part.verts, part.weights):
        v = bm.verts.new(tuple(to_blender(p)))
        for bone, value in w.items():
            if value <= 0.0:
                continue
            if bone not in groups:
                groups[bone] = obj.vertex_groups.new(name=bone).index
            v[deform][groups[bone]] = value
    bm.verts.ensure_lookup_table()
    for ids, m in zip(part.faces, part.face_mats):
        try:
            face = bm.faces.new([bm.verts[i] for i in ids])
        except ValueError:
            continue
        face.material_index = names.index(m)
        face.smooth = smooth
    if part.closed:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj.parent = armature
    mod = obj.modifiers.new('Armature', 'ARMATURE')
    mod.object = armature
    return obj
