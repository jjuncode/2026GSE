# -*- coding: utf-8 -*-
# 블렌더 메시판 검사의 색표와 동작 시계. 색은 덩어리판( player.py ) 그대로 쓰고, 메시에서만 생긴 면 몇 개를 더한다
from pixel3d import Material
from player import ANIMS, BODY, CANVAS, EYE, LOOP_PERIOD, LOOP_STRIDE, MATERIALS as BASE_MATERIALS, PHASE_ANIMS, SCALE
from timing import phase_to_time, skill_length, time_to_phase

MATERIALS = dict(BASE_MATERIALS)
# 두건 안쪽. 얼굴 둘레가 그늘로 떨어져야 두건이 얼굴을 감싼 게 읽힌다
MATERIALS['hood_in'] = Material([(14, 26, 30), (20, 36, 40)], outline=(10, 18, 20))

# 칼날 재질은 자세의 glow 값으로 갈아 끼운다 ( 패링 창, 반격 )
GLOW_SWAP = {1: {'blade': 'blade_glow'}, 2: {'blade': 'blade_gold'}}

RIG_NAME = 'player_rig'

# 메시라 방향은 숫자일 뿐이다. 11.25 도 간격이면 돌 때 장이 끊겨 보이지 않는다 ( 게임은 JSON dirs 길이를 읽는다 )
DIR_COUNT = 32

# ------------------------------------------------------------ 동작 시계 ( 망토를 실제 초 위에서 흔든다 )

M_PER_TILE = 1.5
RUN_SPEED = 4.0 * M_PER_TILE  # Game.config player.move_speed 600 cm
GUARD_RATE = 0.4  # guard.move_speed_rate

# 이동기. ( 움직이는 초, 거리 m ) - SkillData client_movement
DASH_MOVES = {'skill_110': (0.3, 5.0), 'skill_111': (0.45, 4.0)}

# 판정 창이 없는 한 번짜리 동작 길이. 스킬은 AnimationData 에서 읽는다
ONCE_LENGTH = {'skill_110': 0.42, 'skill_111': 0.55, 'hit': 0.6, 'parried': 1.0, 'death': 1.2, 'parry_success': 1.0, 'guard': 0.3, 'parry': 0.3}


def clock(anim):
    # ( 길이 초, 바퀴 수, 초 -> 그림 시각, 그림 시각 -> 초, 초 -> 앞으로 간 거리 m )
    def still(time):
        return 0.0

    if anim in LOOP_STRIDE:
        speed = RUN_SPEED
        if anim == 'guard_walk':
            speed = RUN_SPEED * GUARD_RATE
        length = LOOP_STRIDE[anim] * M_PER_TILE / speed
        return length, 3, lambda s: s / length, lambda t: t * length, lambda s: s * speed
    if anim in LOOP_PERIOD:
        length = LOOP_PERIOD[anim]
        return length, 3, lambda s: s / length, lambda t: t * length, still
    if anim in PHASE_ANIMS:
        skill = PHASE_ANIMS[anim]
        length = skill_length(skill)
        return length, 1, lambda s: time_to_phase(skill, s / length), lambda t: phase_to_time(skill, t) * length, still
    length = ONCE_LENGTH.get(anim, 0.6)
    travel = still
    if anim in DASH_MOVES:
        move_sec, distance = DASH_MOVES[anim]

        def travel(time):
            return distance * min(time, move_sec) / move_sec

    return length, 1, lambda s: s / length, lambda t: t * length, travel
