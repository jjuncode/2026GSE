# -*- coding: utf-8 -*-
# 블렌더 뼈대와 rig.py 자세 사이의 다리. bpy 없이 돈다( 관절 자리만 계산 ).
# 좌표는 pixel3d 기준( +x 앞, +y 오른쪽, +z 위 ). 블렌더로 넘길 땐 to_blender 로 바꾼다
import math

import numpy as np

from pixel3d import basis_from_axis, normalize, pitch_matrix, roll_matrix, yaw_matrix
from rig import Builder, direction, polar, two_bone, vec


def to_blender(p):
    # 게임 투영이 실제 카메라의 거울상이라 pixel3d 캐릭터는 오른쪽이 +y 다.
    # x 와 y 를 맞바꿔 뒤집으면 블렌더에서 -Y 를 보고 오른손이 -X 인 보통 사람이 된다( 자기 자신이 역행렬 )
    return np.array([-p[1], -p[0], p[2]], dtype=float)


def from_blender(b):
    return np.array([-b[1], -b[0], b[2]], dtype=float)


def slerp_rot(a, b, t):
    # 두 회전 사이. 각도가 작아서 열 벡터 섞고 다시 직교화로 충분
    m = a * (1.0 - t) + b * t
    x = normalize(m[:, 0])
    z = normalize(m[:, 2] - x * float(np.dot(m[:, 2], x)))
    y = np.cross(z, x)
    return np.stack([x, y, z], axis=1)


SWORD_BACK = 0.07  # 손 중심에서 손잡이 끝까지
SWORD_LEN = 0.10 + 0.66 + 0.07  # 손 중심에서 칼끝까지
HAND_LEN = 0.08
FOOT_FWD = 0.14
FOOT_DOWN = 0.05


def finish(j, body):
    # 관절 자리에서 뼈마다 ( 머리, 꼬리, 굽는 쪽 ) 을 뽑는다. 쉬는 자세와 움직인 자세가 같은 함수를 지나야 비틀림이 안 생긴다
    up = vec(0.0, 0.0, 1.0)
    f = {}
    f['hips'] = (j['pelvis'], j['pelvis'] + j['hips_rot'] @ vec(0.0, 0.0, 0.1), j['hips_rot'] @ vec(1.0, 0.0, 0.0))
    f['spine'] = (j['pelvis'], j['belly'], j['spine_rot'] @ vec(1.0, 0.0, 0.0))
    f['chest'] = (j['belly'], j['neck'], j['chest_rot'] @ vec(1.0, 0.0, 0.0))
    f['head'] = (j['neck'], j['neck'] + j['head_rot'] @ vec(0.0, 0.0, 0.40), j['head_rot'] @ vec(1.0, 0.0, 0.0))
    for side in ('R', 'L'):
        s = side.lower()
        pole = j['arm_pole_' + s]
        hand_dir = normalize(j['hand_' + s] - j['elbow_' + s])
        f['upper_arm.' + side] = (j['shoulder_' + s], j['elbow_' + s], pole)
        f['forearm.' + side] = (j['elbow_' + s], j['hand_' + s], pole)
        f['hand.' + side] = (j['hand_' + s], j['hand_' + s] + hand_dir * HAND_LEN, pole)
        knee_pole = j['knee_pole_' + s]
        f['thigh.' + side] = (j['hip_' + s], j['knee_' + s], knee_pole)
        f['shin.' + side] = (j['knee_' + s], j['ankle_' + s], knee_pole)
        toe = j['ankle_' + s] + j['toe_dir'] * FOOT_FWD - j['up'] * FOOT_DOWN
        f['foot.' + side] = (j['ankle_' + s], toe, j['up'])
    f['cape.1'] = (j['cape_top'], j['cape_mid'], j['cape_rot'] @ vec(-1.0, 0.0, 0.0))
    f['cape.2'] = (j['cape_mid'], j['cape_low'], j['low_rot'] @ vec(-1.0, 0.0, 0.0))
    sword_dir = j['sword_dir']
    f['sword'] = (j['hand_r'] - sword_dir * SWORD_BACK, j['hand_r'] + sword_dir * SWORD_LEN, j['sword_rot'] @ vec(1.0, 0.0, 0.0))
    return f


# 부모 -> 자식 순서. 전부 떨어진 뼈( use_connect 끔 )라 자세를 절대 위치로 박을 수 있다
BONES = [
    ('root', None),
    ('hips', 'root'),
    ('spine', 'hips'),
    ('chest', 'spine'),
    ('head', 'chest'),
    ('upper_arm.R', 'chest'), ('forearm.R', 'upper_arm.R'), ('hand.R', 'forearm.R'), ('sword', 'hand.R'),
    ('upper_arm.L', 'chest'), ('forearm.L', 'upper_arm.L'), ('hand.L', 'forearm.L'),
    ('cape.1', 'chest'), ('cape.2', 'cape.1'),
    ('thigh.R', 'hips'), ('shin.R', 'thigh.R'), ('foot.R', 'shin.R'),
    ('thigh.L', 'hips'), ('shin.L', 'thigh.L'), ('foot.L', 'shin.L'),
]


def pose_joints(p, body):
    # rig.solve_humanoid 와 같은 식. 다른 점은 등을 두 마디로 나눠 숙임을 반씩 나눈 것 - 허리가 한 점에서 꺾이지 않게
    j = {}
    hips_rot = yaw_matrix(p['hip_yaw'])
    chest_rot = yaw_matrix(p['hip_yaw'] + p['twist']) @ roll_matrix(p['side']) @ pitch_matrix(-p['lean'])
    spine_rot = slerp_rot(hips_rot, chest_rot, 0.5)

    pelvis = vec(*p['root']) + vec(0.0, 0.0, body['hip_z'])
    belly = pelvis + spine_rot @ vec(0.0, 0.0, body['spine'] * 0.45)
    neck = belly + chest_rot @ vec(0.0, 0.0, body['spine'] * 0.55 + 0.04)
    head_rot = chest_rot @ yaw_matrix(p['head_yaw'] - p['twist'] * 0.5) @ pitch_matrix(p['head_pitch'] + p['lean'] * 0.6)

    shoulder_w = body['shoulder_w']
    shoulder_r = neck + chest_rot @ vec(-0.01, shoulder_w, -0.07)
    shoulder_l = neck + chest_rot @ vec(-0.01, -shoulder_w, -0.07)

    hand_r = pelvis + polar(*p['hand_r']) - vec(0.0, 0.0, body['hip_z'])
    hand_l = pelvis + polar(*p['hand_l']) - vec(0.0, 0.0, body['hip_z'])
    hand_r[2] = p['hand_r'][2] + p['root'][2]
    hand_l[2] = p['hand_l'][2] + p['root'][2]

    sword_dir = direction(p['sword_yaw'], p['sword_pitch'])
    grip = hand_r - sword_dir * 0.11
    two = p['two_hand']
    hand_l = hand_l * (1.0 - two) + grip * two

    pole_r = chest_rot @ vec(-0.6, 0.7, -0.5)
    pole_l = chest_rot @ vec(-0.6, -0.7, -0.5)
    elbow_r, hand_r = two_bone(shoulder_r, hand_r, body['upper_arm'], body['forearm'], pole_r)
    elbow_l, hand_l = two_bone(shoulder_l, hand_l, body['upper_arm'], body['forearm'], pole_l)

    hip_w = body['hip_w']
    hip_r = pelvis + hips_rot @ vec(0.0, hip_w, -0.04)
    hip_l = pelvis + hips_rot @ vec(0.0, -hip_w, -0.04)
    ankle_r = vec(*p['foot_r']) + vec(0.0, 0.0, body['ankle_z'])
    ankle_l = vec(*p['foot_l']) + vec(0.0, 0.0, body['ankle_z'])
    knee_pole_r = hips_rot @ vec(1.0, 0.25, 0.0)
    knee_pole_l = hips_rot @ vec(1.0, -0.25, 0.0)
    knee_r, ankle_r = two_bone(hip_r, ankle_r, body['thigh'], body['shin'], knee_pole_r)
    knee_l, ankle_l = two_bone(hip_l, ankle_l, body['thigh'], body['shin'], knee_pole_l)

    cape_rot = chest_rot @ yaw_matrix(p['cape_side']) @ pitch_matrix(-p['cape'])
    cape_top = neck + chest_rot @ vec(-0.13, 0.0, -0.05)
    cape_mid = cape_top + cape_rot @ vec(-0.04, 0.0, -0.36)
    low_rot = cape_rot @ pitch_matrix(-p['cape'] * 0.5)
    cape_low = cape_mid + low_rot @ vec(-0.01, 0.0, -0.30)

    sword_rot = basis_from_axis(sword_dir) @ yaw_matrix(p['sword_roll'])

    j.update(pelvis=pelvis, belly=belly, neck=neck, hips_rot=hips_rot, spine_rot=spine_rot, chest_rot=chest_rot, head_rot=head_rot,
             shoulder_r=shoulder_r, shoulder_l=shoulder_l, elbow_r=elbow_r, elbow_l=elbow_l, hand_r=hand_r, hand_l=hand_l,
             arm_pole_r=pole_r, arm_pole_l=pole_l, hip_r=hip_r, hip_l=hip_l, knee_r=knee_r, knee_l=knee_l,
             ankle_r=ankle_r, ankle_l=ankle_l, knee_pole_r=knee_pole_r, knee_pole_l=knee_pole_l,
             toe_dir=hips_rot @ vec(1.0, 0.0, 0.0), up=vec(0.0, 0.0, 1.0),
             cape_top=cape_top, cape_mid=cape_mid, cape_low=cape_low, cape_rot=cape_rot, low_rot=low_rot,
             sword_dir=sword_dir, sword_rot=sword_rot)
    return j


def posed_frames(p, body, cape=None):
    # 회전베기 · 구르기의 몸 전체 회전( spin, tumble )까지 입힌 뼈 자리. 방향( 8 방향 ) 회전은 광선 쪽에서 한다
    # cape = ( 가운데, 끝 ) 를 주면 망토는 그 자리로 ( simulate_cape 결과 )
    f = finish(pose_joints(p, body), body)
    b = Builder(p['spin'], p['tumble'], p['pivot'])
    out = {}
    for name, (head, tail, zref) in f.items():
        out[name] = (b.at(head), b.at(tail), b.rot @ zref)
    out['root'] = (vec(0.0, 0.0, 0.0), vec(0.3, 0.0, 0.0), vec(0.0, 0.0, 1.0))
    if cape is not None:
        mid, low = cape
        top = out['cape.1'][0]
        out['cape.1'] = (top, mid, out['cape.1'][2])
        out['cape.2'] = (mid, low, out['cape.2'][2])
    return out


# ------------------------------------------------------------ 망토 2 차 움직임

CAPE_FREQ = 2.2  # 목표 자세로 돌아가는 고유 진동 ( 초당 ). 낮을수록 늦게 따라온다
CAPE_DRAG = (7.0, 9.0)  # 공기 저항. 끝마디가 더 잘 날린다
CAPE_DT = 1.0 / 240.0


def cape_targets(p, body):
    f = posed_frames(p, body)
    return f['cape.1'][0], f['cape.1'][1], f['cape.2'][1], f['hips'][2]


def simulate_cape(pose_at, duration, loops, travel_at, body, sample_times):
    # 망토 두 마디를 질점 둘로. 목표( 동작이 정한 망토 각 )로 스프링이 당기고, 공기 저항은 세상 기준 속도에 걸린다.
    # 그래서 달리면 뒤로 날리고, 돌면 바깥으로 퍼지고, 멈추면 한 번 더 넘어갔다 돌아온다.
    # pose_at( 초 ) -> 자세, travel_at( 초 ) -> 앞으로 간 거리( m ). 반복 동작은 loops 바퀴 돌려 마지막 바퀴를 쓴다
    omega2 = (2.0 * math.pi * CAPE_FREQ) ** 2
    total = duration * loops
    steps = int(math.ceil(total / CAPE_DT))
    start = duration * (loops - 1)

    def world_targets(time):
        local_time = time % duration if loops > 1 else min(time, duration)
        lap = math.floor(time / duration) if loops > 1 else 0
        top, mid, low, fwd = cape_targets(pose_at(local_time), body)
        shift = vec(travel_at(local_time) + lap * travel_at(duration), 0.0, 0.0)
        return top + shift, mid + shift, low + shift, fwd, shift

    top, mid, low, _, _ = world_targets(0.0)
    len1 = float(np.linalg.norm(mid - top))
    len2 = float(np.linalg.norm(low - mid))
    pos = [mid.copy(), low.copy()]
    vel = [vec(0.0, 0.0, 0.0), vec(0.0, 0.0, 0.0)]

    wanted = sorted(sample_times)
    out = {}
    cursor = 0
    for step in range(steps + 1):
        time = step * CAPE_DT
        top, mid, low, fwd, shift = world_targets(time)
        if step > 0:
            for i, target in enumerate((mid, low)):
                acc = omega2 * (target - pos[i]) - CAPE_DRAG[i] * vel[i]
                vel[i] = vel[i] + acc * CAPE_DT
                pos[i] = pos[i] + vel[i] * CAPE_DT
                # 몸 앞으로는 못 들어간다
                ahead = float(np.dot(pos[i] - target, fwd)) - 0.02
                if ahead > 0.0:
                    pos[i] = pos[i] - fwd * ahead
            # 마디 길이 고정 ( 망토 메시가 늘어나지 않게 )
            fixed1 = top + normalize(pos[0] - top) * len1
            fixed2 = fixed1 + normalize(pos[1] - fixed1) * len2
            vel[0] = vel[0] + (fixed1 - pos[0]) / CAPE_DT
            vel[1] = vel[1] + (fixed2 - pos[1]) / CAPE_DT
            pos[0] = fixed1
            pos[1] = fixed2
        while cursor < len(wanted) and start + wanted[cursor] <= time + CAPE_DT * 0.5:
            out[wanted[cursor]] = (pos[0] - shift, pos[1] - shift)
            cursor += 1
    while cursor < len(wanted):
        out[wanted[cursor]] = (pos[0] - shift, pos[1] - shift)
        cursor += 1
    return out


def anim_capes(look, anim, body):
    # 시트에 실을 시각마다 망토 자리. look.clock 이 동작의 실제 길이와 이동 거리를 준다
    fn, times = look.ANIMS[anim]
    length, loops, to_t, to_sec, travel = look.clock(anim)
    seconds = {}
    for t in times:
        seconds[t] = to_sec(t)
    result = simulate_cape(lambda s: fn(to_t(s)), length, loops, travel, body, list(seconds.values()))
    return {t: result[s] for t, s in seconds.items()}


def rest_frames(body):
    # 쉬는 자세. 팔을 45 도 벌린 A 자세, 다리는 곧게. 뼈 길이는 BODY 그대로
    j = {}
    eye = np.eye(3)
    pelvis = vec(0.0, 0.0, body['hip_z'])
    belly = pelvis + vec(0.0, 0.0, body['spine'] * 0.45)
    neck = belly + vec(0.0, 0.0, body['spine'] * 0.55 + 0.04)
    j.update(pelvis=pelvis, belly=belly, neck=neck, hips_rot=eye, spine_rot=eye, chest_rot=eye, head_rot=eye)
    for s, sign in (('r', 1.0), ('l', -1.0)):
        shoulder = neck + vec(-0.01, body['shoulder_w'] * sign, -0.07)
        arm = normalize(vec(0.0, 0.7 * sign, -0.72))
        elbow = shoulder + arm * body['upper_arm']
        hand = elbow + arm * body['forearm']
        j['shoulder_' + s] = shoulder
        j['elbow_' + s] = elbow
        j['hand_' + s] = hand
        j['arm_pole_' + s] = vec(-0.6, 0.7 * sign, -0.5)
        hip = pelvis + vec(0.0, body['hip_w'] * sign, -0.04)
        knee = hip + vec(0.0, 0.0, -body['thigh'])
        j['hip_' + s] = hip
        j['knee_' + s] = knee
        j['ankle_' + s] = knee + vec(0.0, 0.0, -body['shin'])
        j['knee_pole_' + s] = vec(1.0, 0.25 * sign, 0.0)
    j['toe_dir'] = vec(1.0, 0.0, 0.0)
    j['up'] = vec(0.0, 0.0, 1.0)
    cape_top = neck + vec(-0.13, 0.0, -0.05)
    j['cape_top'] = cape_top
    j['cape_mid'] = cape_top + vec(-0.04, 0.0, -0.36)
    j['cape_low'] = j['cape_mid'] + vec(-0.01, 0.0, -0.30)
    j['cape_rot'] = eye
    j['low_rot'] = eye
    j['sword_dir'] = vec(1.0, 0.0, 0.0)
    j['sword_rot'] = basis_from_axis(j['sword_dir'])
    f = finish(j, body)
    f['root'] = (vec(0.0, 0.0, 0.0), vec(0.3, 0.0, 0.0), vec(0.0, 0.0, 1.0))
    return f


def frame_matrix(head, tail, zref):
    # 블렌더 뼈 행렬( 열 = x, y, z, 위치 ). y 가 머리 -> 꼬리
    h = to_blender(head)
    t = to_blender(tail)
    z0 = to_blender(zref)
    y = normalize(t - h)
    z = z0 - y * float(np.dot(z0, y))
    if np.linalg.norm(z) < 1e-6:
        z = np.cross(y, vec(1.0, 0.0, 0.0))
    z = normalize(z)
    x = np.cross(y, z)
    m = np.eye(4)
    m[:3, 0] = x
    m[:3, 1] = y
    m[:3, 2] = z
    m[:3, 3] = h
    return m
