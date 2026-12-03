#!/usr/bin/env python3
"""
FTC BIOBUZZ 2026-2027 — робот «ШМЕЛЬ» (параметрический CAD на CadQuery).

Все детали — реальные артикулы goBILDA / REV (см. bom.py). Размеры деталей
сняты с официальных STEP-файлов производителя (bbox), положения — на сетке 8 мм
решётчатых пластин goBILDA 1116 (каждое отверстие под вал — существующее
отверстие сетки, рассверленное до 14 мм).

Система координат (мм):
  X — вправо (если смотреть спереди назад... точнее: стоя сзади робота лицом к интейку),
  Y — вперёд (к интейку), Z — вверх, Z=0 — поверхность плиток поля.
  Перед робота (+Y) — интейк. Выстрел — назад-вверх (−Y).

Запуск:  python robot.py            -> out/shmel.step, out/shmel.glb, out/parts.json
"""
import json
import math
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
FONT = os.path.join(HERE, "..", "..", "..", "brand", "fonts", "InterDisplay-Bold.otf")
TEAM_NUMBER = os.environ.get("TEAM_NUMBER", "12345")

# ---------------------------------------------------------------- геометрия
# Шасси goBILDA Strafer V7 (3209-0001-0007): из официального STEP
RAIL_X_IN, RAIL_X_OUT = 132.0, 180.0       # внутренняя/внешняя грань рамы
RAIL_LEN = 432.0                           # 1120-0017-0432
AXLE_Z = 52.0                              # ось колёс (колесо Ø104)
RAIL_Z0, RAIL_Z1 = AXLE_Z - 24, AXLE_Z + 24   # 28..76
WHEEL_Y = 168.0
WHEEL_X0, WHEEL_X1 = 187.8, 226.2          # ширина колеса 38.4
WHEEL_D = 104.0

# Боковые пластины 1116-0232-0424 (232 x 424 x 2.5), стоят на раме
PL_T = 2.5
PL_Y0, PL_Y1 = -212.0, 212.0
PL_Z0, PL_Z1 = RAIL_Z1, RAIL_Z1 + 232.0    # 76..308
PL_X = RAIL_X_IN                            # внутренняя грань пластины = 132

# Рампа: верхняя поверхность  Y/2 + Z = C_RAMP  (уклон 1:2 = 26.565°)
SLOPE = math.atan2(1, 2)                    # 26.565°
SLOPE_DEG = math.degrees(SLOPE)
N = (math.sin(SLOPE), math.cos(SLOPE))      # нормаль к рампе (Y,Z) = (0.447, 0.894)
D = (math.cos(SLOPE), -math.sin(SLOPE))     # вниз по рампе  (0.894, -0.447)
K = math.hypot(0.5, 1.0)                    # 1.118
C_RAMP = 94.15
POLY_T = 1.5                                # поликарбонат 1117 = 1.5 мм

# Валы (Y, Z) — все на сетке 8 мм
FR = (184.0, 104.0)      # передний валик интейка, GripForce Gecko 72 мм 15A
R1 = (120.0, 136.0)      # v3: ролик-«огибатель» — мяч обходит его снизу и уходит вертикально в турель      # ролики конвейера, Gecko 48 мм
R2 = (56.0, 160.0)
R3 = (-8.0, 192.0)
FW = (-64.0, 248.0)      # флайвил, Gecko 96 мм + стальные маховики 82 мм
M_FR = (184.0, 216.0)    # мотор интейка (ремень GT2 264 мм, межосевое 112)
M_CV = (120.0, 240.0)    # мотор конвейера (ремень GT2 264 мм)
M_FW = (32.0, 248.0)     # мотор флайвила (ремень GT2 232 мм, межосевое 96)
SUP1 = (16.0, 80.0)      # опорные стойки рампы REX 264 мм
SUP2 = (-48.0, 112.0)
HOOD_S1 = (-128.0, 152.0)  # стойки рёбер капота
HOOD_S2 = (-160.0, 184.0)
SERVO_S = (-128.0, 104.0)  # стойка крепления сервы шлюза
TOP_F = (200.0, 280.0)     # верхние стяжки жёсткости (v3: ниже — пластины укорочены до 292)
TOP_R = (-200.0, 280.0)

# ---------------------------------------------------------------- v3: турель
PLATE_TOP = 292.0          # пластины 1116-0232-0424 укорочены на 2 верхних ряда (308 -> 292)
M_IN = (-40.0, 136.0)      # мотор интейка/конвейера (внутри правой пластины), ремень GT2 360 -> R1
WRAP_R = 55.6              # радиус пути центра мяча вокруг R1 (сжатие 5,4 мм)
TURRET_Y = R1[0] - WRAP_R  # 64.4 — вертикальная ось турели = вертикальный участок пути мяча
DECK_Z = (156.0, 162.0)    # неподвижная плита турели (печать)
BEARING_Z = (162.0, 170.0) # подшипник 1600-0001-0120 (Ø120 x 142.8 x 8)
GEAR_Z = (170.5, 180.5)    # поворотное основание с зубчатым венцом MOD 0.8, 190 зубьев (Ø152)
RING_T, RING_MOD = 190, 0.8
PINION_T = 48              # латунная шестерня сервы 2305-0025-0048
GEAR_CD = (RING_T + PINION_T) * RING_MOD / 2      # 95.2 — межосевое
TURRET_RANGE = 30.0        # ± градусов (щёки не задевают боковые пластины)
FW_U, FW_Z = 75.0, 233.0   # ось флайвила в СК турели: u — вдоль выстрела (назад), Z — высота
FWM_U = -61.0              # мотор флайвила (ремень GT2 312, межосевое 136)
CHEEK_IN = 56.0            # внутренняя грань щёк 1116-0088-0232 (зазор 112 мм)
ROOF_Z = (288.0, 291.0)    # крыша (печать, соты)
BALL1_Z = 190.0            # мяч №1 ждёт под флайвилом, его держит шлюз

R_GECKO72 = 38.4   # реальный наружный Ø по STEP: 76.8
R_GECKO48 = 25.45  # 50.9
R_GECKO96 = 51.4   # 102.8
BALL_R = 71.1 / 2  # POLLEN Ø2.8" (7.1 см)
GT2_20T_PD = 12.73
HOOD_R = 109.0     # внутренний радиус капота от оси флайвила
EXIT_DEG = 60.0    # угол вылета мяча над горизонтом

LANE_HALF = 44.0   # узкая рампа 88 мм
WIDE_HALF = 108.0  # широкая рампа 216 мм
LIP_Z = 8.0


def ramp_z(y):
    return C_RAMP - y / 2.0


def dist_to_ramp(p):
    return (p[0] / 2 + p[1] - C_RAMP) / K


FW_NORMAL = dist_to_ramp(FW)
FW_FOOT = (FW[0] - FW_NORMAL * N[0], FW[1] - FW_NORMAL * N[1])
LIP_Y = 2 * (C_RAMP - LIP_Z)


def s_of(y):
    """координата вдоль рампы (вниз по склону) от «подошвы» флайвила"""
    return (y - FW_FOOT[0]) / D[0]


def ramp_pt(s, w=0.0):
    """точка на рампе: s — вдоль склона вниз от подошвы флайвила, w — по нормали"""
    return (FW_FOOT[0] + s * D[0] + w * N[0], FW_FOOT[1] + s * D[1] + w * N[1])


S_LIP = s_of(LIP_Y)
S_NARROW_END = 200.0
S_WIDE_START = 195.0

# ---------------------------------------------------------------- реестр деталей
PARTS = []

COL = {
    "alu": (0.80, 0.82, 0.85, 1.0),
    "alu_plate": (0.78, 0.80, 0.84, 0.55),
    "steel": (0.55, 0.57, 0.60, 1.0),
    "black": (0.10, 0.10, 0.11, 1.0),
    "dark": (0.22, 0.23, 0.25, 1.0),
    "yellow": (0.98, 0.78, 0.10, 1.0),
    "goBILDA_yellow": (0.99, 0.80, 0.0, 1.0),
    "gecko_green": (0.30, 0.75, 0.35, 1.0),
    "gecko_black": (0.16, 0.17, 0.18, 1.0),
    "poly": (0.75, 0.88, 1.00, 0.35),
    "print": (0.95, 0.45, 0.10, 1.0),       # печатные детали — оранжевые
    "rev_orange": (0.95, 0.40, 0.05, 1.0),
    "rev_black": (0.15, 0.15, 0.16, 1.0),
    "battery": (0.10, 0.35, 0.75, 1.0),
    "belt": (0.08, 0.08, 0.08, 1.0),
    "red": (0.85, 0.10, 0.12, 1.0),
    "blue": (0.10, 0.30, 0.85, 1.0),
    "white": (0.97, 0.97, 0.97, 1.0),
    "pollen": (1.00, 0.86, 0.05, 1.0),
    "lens": (0.05, 0.05, 0.08, 1.0),
}


def add(name, shape, color, step, sku=None, kind="part", note=""):
    if isinstance(shape, cq.Workplane):
        shape = shape.val() if len(shape.vals()) == 1 else cq.Compound.makeCompound(
            [v for v in shape.vals() if isinstance(v, cq.Shape)])
    assert name not in {p["name"] for p in PARTS}, name
    PARTS.append(dict(name=name, shape=shape, color=COL[color] if isinstance(color, str) else color,
                      step=step, sku=sku, kind=kind, note=note))
    return shape


# ---------------------------------------------------------------- примитивы
def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl_x(r, x0, x1, y, z):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def cyl_y(r, y0, y1, x, z):
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


def cyl_z(r, z0, z1, x, y):
    return cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0))


def poly_yz(pts, x0, x1):
    """призма по контуру в плоскости YZ (точки (Y,Z)), выдавленная по X от x0 до x1"""
    return cq.Workplane("YZ").polyline(pts).close().extrude(x1 - x0).translate((x0, 0, 0))


def arc_pts(cy, cz, r, a0, a1, n=48):
    return [(cy + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def arc_band(cy, cz, r_in, r_out, a0, a1, x0, x1, n=48):
    pts = arc_pts(cy, cz, r_out, a0, a1, n) + arc_pts(cy, cz, r_in, a1, a0, n)
    return poly_yz(pts, x0, x1)


def ring_x(r_out, r_in, x0, x1, y, z):
    return cyl_x(r_out, x0, x1, y, z).cut(cyl_x(r_in, x0 - 1, x1 + 1, y, z))


def star_x(r_out, r_in, n, x0, x1, y, z, twist=0.35):
    pts = []
    for i in range(2 * n):
        a = math.pi * i / n + (twist if i % 2 else 0)
        r = r_out if i % 2 == 0 else r_in
        pts.append((y + r * math.cos(a), z + r * math.sin(a)))
    return poly_yz(pts, x0, x1)


def on_ramp(wp):
    """локальная СК рампы: x=X, y=s (вниз по склону от подошвы флайвила), z=w (нормаль) -> глобальная"""
    return wp.rotate((0, 0, 0), (1, 0, 0), -SLOPE_DEG).translate((0, FW_FOOT[0], FW_FOOT[1]))


def belt_x(p1, r1, p2, r2, x0, width=6.0, t=1.4):
    """замкнутый ремень вокруг двух шкивов (по делительным радиусам)"""
    def hull(rad1, rad2):
        (y1, z1), (y2, z2) = p1, p2
        dy, dz = y2 - y1, z2 - z1
        L = math.hypot(dy, dz)
        a = math.atan2(dz, dy)
        phi = math.acos((rad1 - rad2) / L)
        pts = []
        for i in range(25):
            t_ = a + phi + (2 * math.pi - 2 * phi) * i / 24
            pts.append((y1 + rad1 * math.cos(t_), z1 + rad1 * math.sin(t_)))
        for i in range(25):
            t_ = a - phi + 2 * phi * i / 24
            pts.append((y2 + rad2 * math.cos(t_), z2 + rad2 * math.sin(t_)))
        return pts
    outer = poly_yz(hull(r1 + t, r2 + t), x0, x0 + width)
    inner = poly_yz(hull(r1, r2), x0 - 1, x0 + width + 1)
    return outer.cut(inner)


# ---------------------------------------------------------------- готовые узлы
def u_channel(length_axis, length, a0, cx, cy, cz, open_dir="down", holes=True):
    """U-канал goBILDA 1120 48x48 стенка 2.5; length_axis 'x'|'y'; a0 — начало по оси длины"""
    w, t = 48.0, 2.5
    if length_axis == "y":
        outer = box(cx - w / 2, cx + w / 2, a0, a0 + length, cz - w / 2, cz + w / 2)
        inner = box(cx - w / 2 + t, cx + w / 2 - t, a0 - 1, a0 + length + 1, cz - w / 2 - 1, cz + w / 2 - t)
        ch = outer.cut(inner)
        if holes:
            n = int(round(length / 24)) - 1
            for i in range(n):
                ch = ch.cut(cyl_z(7, cz + w / 2 - t - 1, cz + w / 2 + 1, cx, a0 + 24 * (i + 1)))
    else:
        outer = box(a0, a0 + length, cy - w / 2, cy + w / 2, cz - w / 2, cz + w / 2)
        inner = box(a0 - 1, a0 + length + 1, cy - w / 2 + t, cy + w / 2 - t, cz - w / 2 - 1, cz + w / 2 - t)
        ch = outer.cut(inner)
        if holes:
            n = int(round(length / 24)) - 1
            for i in range(n):
                ch = ch.cut(cyl_z(7, cz + w / 2 - t - 1, cz + w / 2 + 1, a0 + 24 * (i + 1), cy))
    return ch


def yellow_jacket_x(face_x, direction, y, z, ratio_len=40.0, name="", step=0, sku=""):
    """Мотор goBILDA 5203: фланец 40x40 у face_x, корпус уходит в direction (+1/-1) по X,
    вал 8 мм REX 24 мм выходит в -direction. Габарит по STEP: 131.4 мм вместе с валом."""
    d = direction
    parts = []
    gb0, gb1 = face_x, face_x + d * ratio_len
    face = box(min(face_x, face_x + d * 6), max(face_x, face_x + d * 6), y - 20, y + 20, z - 20, z + 20)
    gear = cyl_x(18.5, min(gb0, gb1), max(gb0, gb1), y, z)
    can0, can1 = gb1, face_x + d * 107.0
    can = cyl_x(19.25, min(can0, can1), max(can0, can1), y, z)
    shaft = cyl_x(4.0, min(face_x, face_x - d * 24), max(face_x, face_x - d * 24), y, z)
    add(f"{name}_gearbox", gear.union(face), "goBILDA_yellow", step, sku, kind="motor")
    add(f"{name}_can", can, "black", step, None, kind="motor_part")
    add(f"{name}_shaft", shaft, "steel", step, None, kind="motor_part")


def gt2_pulley(name, x0, d, y, z, step):
    """шкив GT2 20T 8 мм REX (3422-4008-0020): Ø15.6, длина 18 (зубья 7 + ступица)"""
    teeth = cyl_x(7.8, min(x0, x0 + d * 8), max(x0, x0 + d * 8), y, z)
    hub = cyl_x(6.5, min(x0 + d * 8, x0 + d * 18), max(x0 + d * 8, x0 + d * 18), y, z)
    add(name, teeth.union(hub), "alu", step, "3422-4008-0020")


def flanged_bearing(name, x_face, d, y, z, step):
    """1611-0514-4008: Ø14 x 5, фланец Ø15 x 1"""
    b = cyl_x(7.0, min(x_face, x_face - d * 4), max(x_face, x_face - d * 4), y, z).union(
        cyl_x(7.5, min(x_face, x_face + d * 1), max(x_face, x_face + d * 1), y, z))
    add(name, b, "steel", step, "1611-0514-4008")


def rex_shaft(name, y, z, x0, x1, step, sku="2106-4008-3120"):
    add(name, cyl_x(4.0, x0, x1, y, z), "steel", step, sku, kind="shaft")


def rex_standoff(name, y, z, step):
    add(name, cyl_x(4.0, -PL_X, PL_X, y, z), "alu", step, "1516-4008-2640", kind="standoff")


# ---------------------------------------------------------------- 1. ШАССИ STRAFER V7
def build_chassis():
    for side, sx in (("L", -1), ("R", 1)):
        cx = sx * (RAIL_X_IN + RAIL_X_OUT) / 2
        add(f"S01_rail_{side}", u_channel("y", RAIL_LEN, -RAIL_LEN / 2, cx, 0, AXLE_Z), "alu", 1, "1120-0017-0432")
    for nm, cy in (("center", 0.0), ("rear", -168.0)):
        add(f"S01_crossbeam_{nm}", u_channel("x", 264.0, -132.0, 0, cy, AXLE_Z), "alu", 1, "1120-0010-0264")
        for sx in (-1, 1):
            x0 = sx * 119.6 if sx > 0 else -132.4
            add(f"S01_quadblock_{nm}_{'R' if sx > 0 else 'L'}",
                box(x0, x0 + 12.8, cy - 21.85, cy + 21.85, AXLE_Z - 21.85, AXLE_Z + 21.85), "dark", 1, "1201-0043-0002")
    # приводные модули (моторы внутри рамы, конические шестерни, валы-ступицы)
    for sx in (-1, 1):
        for sy in (-1, 1):
            tag = f"{'R' if sx > 0 else 'L'}{'F' if sy > 0 else 'B'}"
            x = sx * 156.0
            # мотор лежит вдоль рамы, вал к колесу
            y_face = sy * 128.0
            gear = cyl_y(18.5, min(sy * 75, y_face), max(sy * 75, y_face), x, AXLE_Z)
            can = cyl_y(19.25, min(sy * 22, sy * 75), max(sy * 22, sy * 75), x, AXLE_Z)
            add(f"S02_drive_motor_{tag}", gear, "goBILDA_yellow", 2, "5203-2402-0019", kind="motor")
            add(f"S02_drive_motor_{tag}_can", can, "black", 2, None, kind="motor_part")
            miter1 = cyl_y(21.85, min(sy * 131.6, sy * 144.4), max(sy * 131.6, sy * 144.4), x, AXLE_Z)
            add(f"S02_miter_motor_{tag}", miter1, "steel", 2, "2320-4008-0024")
            miter2 = cyl_x(21.85, min(sx * 134.1, sx * 146.9), max(sx * 134.1, sx * 146.9), WHEEL_Y * sy, AXLE_Z)
            add(f"S02_miter_wheel_{tag}", miter2, "steel", 2, "2320-4008-0024")
            hs = cyl_x(5.0, min(sx * 130.7, sx * 203.0), max(sx * 130.7, sx * 203.0), WHEEL_Y * sy, AXLE_Z)
            add(f"S02_hubshaft_{tag}", hs, "steel", 2, "2110-0608-0002", kind="shaft")
    # колёса mecanum GripForce 104 мм
    for sx in (-1, 1):
        for sy in (-1, 1):
            tag = f"{'R' if sx > 0 else 'L'}{'F' if sy > 0 else 'B'}"
            x0, x1 = (WHEEL_X0, WHEEL_X1) if sx > 0 else (-WHEEL_X1, -WHEEL_X0)
            y = WHEEL_Y * sy
            hub = cyl_x(48.7, x0 + 0.5, x0 + 13.2, y, AXLE_Z).union(cyl_x(48.7, x1 - 13.2, x1 - 0.5, y, AXLE_Z))
            hub = hub.union(cyl_x(20, x0, x1, y, AXLE_Z))
            add(f"S03_wheel_{tag}_hub", hub, "black", 3, "3625-0202-0104", kind="wheel")
            # ролики под 45° — «X» при взгляде сверху
            slant = 1 if (sx * sy) > 0 else -1
            rollers = None
            for k in range(10):
                a = 2 * math.pi * k / 10
                r = cq.Workplane("YZ").circle(8.5).extrude(40).translate((-20, 0, 0))
                r = r.rotate((0, 0, 0), (0, 0, 1), 45 * slant)
                r = r.translate((0, 0, 43.5))
                r = r.rotate((0, 0, 0), (1, 0, 0), math.degrees(a))
                r = r.translate(((x0 + x1) / 2, y, AXLE_Z))
                rollers = r if rollers is None else rollers.union(r)
            add(f"S03_wheel_{tag}_rollers", rollers, "goBILDA_yellow", 3, None, kind="wheel_part")


# ---------------------------------------------------------------- 2. БОКОВЫЕ ПЛАСТИНЫ
DRILL = {
    "L": [("FR", FR), ("R1", R1)],
    "R": [("FR", FR), ("R1", R1), ("M_IN", M_IN)],
}


def build_side_plates():
    for side, sx in (("L", -1), ("R", 1)):
        x0, x1 = (PL_X, PL_X + PL_T) if sx > 0 else (-PL_X - PL_T, -PL_X)
        pl = box(x0, x1, PL_Y0, PL_Y1, PL_Z0, PL_Z1)
        for _, (y, z) in DRILL[side]:
            pl = pl.cut(cyl_x(7.0, x0 - 1, x1 + 1, y, z))
        add(f"S04_side_plate_{side}", pl, "alu_plate", 4, "1116-0232-0424",
            note="рассверлить отверстия Ø14 по шаблону")
        # фланцевые подшипники в рассверленных отверстиях валов (снаружи и изнутри — по одному)
        for nm, (y, z) in DRILL[side]:
            if nm.startswith("M_"):
                continue
            flanged_bearing(f"S04_bearing_{side}_{nm}", x1 if sx > 0 else x0, sx, y, z, 4)
        # уголки крепления к раме 1204-0001-0002 (снаружи пластины)
        for i, y in enumerate((-150.0, -50.0, 50.0, 150.0)):
            bx0 = x1 if sx > 0 else x0 - 14
            br = box(bx0, bx0 + 14, y - 9.5, y + 9.5, RAIL_Z1, RAIL_Z1 + 15)
            add(f"S05_angle_{side}{i}", br, "steel", 5, "1204-0001-0002")
    for nm, p in (("sup1", SUP1), ("sup2", SUP2), ("top_front", TOP_F), ("top_rear", TOP_R)):
        rex_standoff(f"S05_standoff_{nm}", p[0], p[1], 5)


# ---------------------------------------------------------------- 3. РАМПА, ВОРОНКА, КАПОТ
def build_ramp():
    # широкая нижняя рампа (вырезать из 1117-0216-0352)
    wide = on_ramp(box(-WIDE_HALF, WIDE_HALF, S_WIDE_START, S_LIP, -2 * POLY_T, -POLY_T))
    add("S06_ramp_wide", wide, "poly", 6, "1117-0216-0352", note=f"отрезать {S_LIP - S_WIDE_START:.0f} мм")
    # воронка: две стенки 40 мм (из 1117-0040-0352)
    for side, sx in (("L", -1), ("R", 1)):
        p0 = (sx * (LANE_HALF + 0.75), S_NARROW_END + 2)
        p1 = (sx * (WIDE_HALF - 0.75), S_LIP - 3)
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ang = math.degrees(math.atan2(p1[0] - p0[0], p1[1] - p0[1]))
        wall = box(-0.75, 0.75, 0, L, 0, 40).rotate((0, 0, 0), (0, 0, 1), -ang).translate((p0[0], p0[1], 0))
        add(f"S06_funnel_wall_{side}", on_ramp(wall), "poly", 6, "1117-0040-0352", note=f"отрезать {L:.0f} мм")
        # печатные держатели губы (крепятся к внутренней стенке рамы)
        s_h = s_of(144.0)            # напротив отверстия рамы №15 от заднего края (Y=+144)
        hx0, hx1 = (WIDE_HALF - 14, RAIL_X_IN) if sx > 0 else (-RAIL_X_IN, -WIDE_HALF + 14)
        pad = on_ramp(box(hx0, hx1, s_h - 14, s_h + 14, -2 * POLY_T - 6, -2 * POLY_T))
        y, zr = ramp_pt(s_h, -2 * POLY_T - 6)
        lx0, lx1 = (RAIL_X_IN - 6, RAIL_X_IN) if sx > 0 else (-RAIL_X_IN, -RAIL_X_IN + 6)
        leg = box(lx0, lx1, y - 12, y + 12, zr - 2, RAIL_Z0 + 32)   # вверх до отверстий рамы (Z≈52)
        add(f"S06_lip_hanger_{side}", pad.union(leg), "print", 6, "PRINT-LIP-HANGER")
    # узкая рампа + капот — одна полоса 88 мм (1117-0088-0352), изогнута по R=109
    narrow = on_ramp(box(-LANE_HALF, LANE_HALF, 0, S_NARROW_END, -POLY_T, 0))
    a_foot = math.degrees(math.atan2(-N[1], -N[0]))     # -116.57°
    a_exit = -90.0 - EXIT_DEG                           # -150°
    hood = arc_band(FW[0], FW[1], HOOD_R, HOOD_R + POLY_T, a_exit, a_foot, -LANE_HALF, LANE_HALF)
    _, _, s_fing, _ = gate_geometry()
    slot = on_ramp(box(-4, 4, -14, s_fing + 4, -6, 3))
    add("S07_ramp_narrow_hood", narrow.union(hood).cut(slot), "poly", 7, "1117-0088-0352",
        note=f"полоса {S_NARROW_END + math.radians(a_foot - a_exit) * HOOD_R:.0f} мм, изгиб R109")
    # стенки дорожки (40 мм) вдоль узкой рампы
    for side, sx in (("L", -1), ("R", 1)):
        w = on_ramp(box(sx * LANE_HALF - (1.5 if sx < 0 else 0), sx * LANE_HALF + (1.5 if sx > 0 else 0),
                        8, S_NARROW_END, 0, 40))
        add(f"S07_lane_wall_{side}", w, "poly", 7, "1117-0040-0352", note=f"отрезать {S_NARROW_END - 8:.0f} мм")
    # рёбра капота (печать) на двух стойках REX
    for side, sx in (("L", -1), ("R", 1)):
        x0, x1 = (LANE_HALF + 1.5, LANE_HALF + 7.5) if sx > 0 else (-LANE_HALF - 7.5, -LANE_HALF - 1.5)
        rib = arc_band(FW[0], FW[1], HOOD_R + POLY_T, HOOD_R + 18, a_exit - 4, a_foot + 6, x0, x1)
        for p in (HOOD_S1, HOOD_S2):
            rib = rib.cut(cyl_x(4.2, x0 - 1, x1 + 1, p[0], p[1]))
        add(f"S07_hood_rib_{side}", rib, "print", 7, "PRINT-HOOD-RIB")
    rex_standoff("S07_standoff_hood1", HOOD_S1[0], HOOD_S1[1], 7)
    rex_standoff("S07_standoff_hood2", HOOD_S2[0], HOOD_S2[1], 7)


# ---------------------------------------------------------------- 4. КОНВЕЙЕР R1-R3
def gecko48(name, x_c, y, z, step):
    add(name, star_x(R_GECKO48, 14.0, 10, x_c - 8, x_c + 8, y, z), "gecko_green", step, "3613-4008-0048", kind="gecko")


def collar(name, x0, y, z, step):
    add(name, ring_x(10.0, 4.0, x0, x0 + 6, y, z), "dark", step, "2923-1024-4008")


def build_conveyor():
    xo = PL_X + PL_T + 1.0          # внешняя грань фланца
    for nm, p, wheels in (("R1", R1, (-38, -14, 14, 38)), ("R2", R2, (-14, 14)), ("R3", R3, (-14, 14))):
        rex_shaft(f"S08_shaft_{nm}", p[0], p[1], -xo - 21, xo + 21, 8)
        for i, xc in enumerate(wheels):
            gecko48(f"S08_gecko48_{nm}_{i}", xc, p[0], p[1], 8)
        cx = [wheels[0] - 8 - 6] + [(a + 8 + b - 8) / 2 - 3 for a, b in zip(wheels, wheels[1:])] + [wheels[-1] + 8]
        for j, c0 in enumerate(cx):
            collar(f"S08_collar_{nm}_{j}", c0, p[0], p[1], 8)
    # шкивы и ремни: R1–R2 слева, R2–R3 справа
    gt2_pulley("S08_pulley_R1_L", -xo, -1, R1[0], R1[1], 8)
    gt2_pulley("S08_pulley_R2_L", -xo, -1, R2[0], R2[1], 8)
    add("S08_belt_R1R2", belt_x(R1, GT2_20T_PD / 2, R2, GT2_20T_PD / 2, -xo - 7.5), "belt", 8, "3423-0006-0184")
    gt2_pulley("S08_pulley_R2_R", xo, 1, R2[0], R2[1], 8)
    gt2_pulley("S08_pulley_R3_R", xo, 1, R3[0], R3[1], 8)
    add("S08_belt_R2R3", belt_x(R2, GT2_20T_PD / 2, R3, GT2_20T_PD / 2, xo + 1.5), "belt", 8, "3423-0006-0184")


# ---------------------------------------------------------------- 5. ИНТЕЙК FR
def build_intake():
    xo = PL_X + PL_T + 1.0
    rex_shaft("S09_shaft_FR", FR[0], FR[1], -xo - 21, xo + 21, 9)
    for i, xc in enumerate((-92, -56, -20, 20, 56, 92)):
        add(f"S09_gecko72_FR_{i}", star_x(R_GECKO72, 22.0, 12, xc - 12, xc + 12, FR[0], FR[1]),
            "gecko_black", 9, "3632-0014-0072", kind="gecko")
        hx = xc + 12 if xc > 0 else xc - 12 - 10.4
        add(f"S09_sonichub_FR_{i}", cyl_x(14.6, hx, hx + 10.4, FR[0], FR[1]), "alu", 9, "1309-0016-4008")
    yellow_jacket_x(-PL_X, 1, M_FR[0], M_FR[1], name="S09_motor_intake", step=9, sku="5203-2402-0014")
    gt2_pulley("S09_pulley_motor_FR", -xo, -1, M_FR[0], M_FR[1], 9)
    gt2_pulley("S09_pulley_FR_L", -xo, -1, FR[0], FR[1], 9)
    add("S09_belt_intake", belt_x(M_FR, GT2_20T_PD / 2, FR, GT2_20T_PD / 2, -xo - 7.5), "belt", 9, "3423-0006-0264")


def build_conveyor_motor():
    xo = PL_X + PL_T + 1.0
    yellow_jacket_x(PL_X, -1, M_CV[0], M_CV[1], name="S10_motor_conveyor", step=10, sku="5203-2402-0014")
    gt2_pulley("S10_pulley_motor_CV", xo, 1, M_CV[0], M_CV[1], 10)
    gt2_pulley("S10_pulley_R1_R", xo, 1, R1[0], R1[1], 10)
    add("S10_belt_conveyor", belt_x(M_CV, GT2_20T_PD / 2, R1, GT2_20T_PD / 2, xo + 1.5), "belt", 10, "3423-0006-0264")


# ---------------------------------------------------------------- 6. ФЛАЙВИЛ
def build_flywheel():
    xo = PL_X + PL_T + 1.0
    rex_shaft("S11_shaft_FW", FW[0], FW[1], -xo - 21, xo + 21, 11)
    for i, xc in enumerate((-14.0, 14.0)):
        add(f"S11_gecko96_{i}", star_x(R_GECKO96, 30.0, 14, xc - 12, xc + 12, FW[0], FW[1]),
            "gecko_green", 11, "3613-0014-0096", kind="gecko")
        hx = xc + 12 if xc > 0 else xc - 12 - 10.4
        hx = (xc - 12 - 10.4) if xc > 0 else (xc + 12)   # ступицы внутрь — между колёсами
        add(f"S11_sonichub_gecko_{i}", cyl_x(14.6, min(hx, hx + 10.4), max(hx, hx + 10.4), FW[0], FW[1]), "alu", 11,
            "1309-0016-4008")
    for i, sx in enumerate((-1, 1)):
        x0 = 54.0 if sx > 0 else -60.0
        add(f"S11_steel_flywheel_{i}", ring_x(41.0, 4.0, x0, x0 + 6, FW[0], FW[1]), "steel", 11, "3628-0032-0082")
        hx = x0 + 6 if sx > 0 else x0 - 10.4
        add(f"S11_sonichub_fly_{i}", cyl_x(14.6, hx, hx + 10.4, FW[0], FW[1]), "alu", 11, "1309-0016-4008")
    yellow_jacket_x(PL_X, -1, M_FW[0], M_FW[1], ratio_len=12.0, name="S11_motor_flywheel", step=11, sku="5203-2402-0001")
    gt2_pulley("S11_pulley_motor_FW", xo, 1, M_FW[0], M_FW[1], 11)
    gt2_pulley("S11_pulley_FW_R", xo, 1, FW[0], FW[1], 11)
    add("S11_belt_flywheel", belt_x(M_FW, GT2_20T_PD / 2, FW, GT2_20T_PD / 2, xo + 1.5), "belt", 11, "3423-0006-0232")


# ---------------------------------------------------------------- 7. ШЛЮЗ (gate)
S_BALL1 = FW_NORMAL and None  # placeholder, вычисляется ниже


def gate_geometry():
    f_reach = math.sqrt((R_GECKO96 + BALL_R) ** 2 - (FW_NORMAL - BALL_R) ** 2)
    s_ball1 = f_reach + 3.6                     # шар №1 вне захвата флайвила
    s_finger = s_ball1 - math.sqrt(BALL_R ** 2 - (BALL_R - 28) ** 2) - 3.5
    pivot = ramp_pt(s_finger, -13.5)
    return f_reach, s_ball1, s_finger, pivot


def build_gate():
    f_reach, s_ball1, s_finger, pivot = gate_geometry()
    # палец (печать), поднят: 28 мм над рампой; прорезь в рампе
    finger = box(-3, 3, -3, 3, 0, 41.5).rotate((0, 0, 0), (1, 0, 0), -SLOPE_DEG).translate((0, pivot[0], pivot[1]))
    add("S12_gate_finger", finger, "print", 12, "PRINT-GATE-FINGER")
    # серва goBILDA 2000-0025-0003 (корпус 40 x 20 x 37): ось выхода по X,
    # корпус лежит ПОД рампой вдоль склона: от оси 10 мм вверх по склону и 30 мм вниз
    srv = on_ramp(box(-43, -6, s_finger - 10, s_finger + 30, -23.5, -3.5))
    add("S12_gate_servo", srv, "black", 12, "2000-0025-0003", kind="servo")
    add("S12_gate_servo_horn", cyl_x(9.5, -6, -3, pivot[0], pivot[1]), "dark", 12, "1906-0025-0032")
    # крепление сервы (печать): площадка под сервой + рычаг до стойки REX
    plate_pts_local = [(s_finger - 14, -23.5), (s_finger + 34, -23.5), (s_finger + 34, -29.5), (s_finger - 14, -29.5)]
    pts = [ramp_pt(s, w) for s, w in plate_pts_local]
    arm = [ramp_pt(s_finger - 14, -29.5), ramp_pt(s_finger - 4, -29.5),
           (SERVO_S[0] + 7, SERVO_S[1] - 3), (SERVO_S[0] + 2, SERVO_S[1] - 8),
           (SERVO_S[0] - 8, SERVO_S[1] - 2), (SERVO_S[0] - 6, SERVO_S[1] + 8)]
    mount = poly_yz(pts, -47, -27).union(poly_yz(arm, -47, -39))
    mount = mount.cut(cyl_x(4.2, -48, -26, SERVO_S[0], SERVO_S[1]))
    add("S12_gate_servo_mount", mount, "print", 12, "PRINT-SERVO-MOUNT")
    rex_standoff("S12_standoff_servo", SERVO_S[0], SERVO_S[1], 12)


# ---------------------------------------------------------------- 8. ЭЛЕКТРОНИКА
def build_electronics():
    xL, xR = -PL_X - PL_T, PL_X + PL_T
    # Control Hub REV-31-1595 (143 x 103 x 32) — справа сзади
    add("S13_control_hub", box(xR + 6, xR + 38, -210, -67, 94, 197), "rev_black", 13, "REV-31-1595", kind="electronics")
    add("S13_control_hub_label", box(xR + 38, xR + 38.6, -200, -77, 159, 189), "rev_orange", 13, None, kind="decal")
    # Expansion Hub REV-31-1153 (143 x 103 x 29.5) — слева сзади, над аккумулятором
    add("S13_expansion_hub", box(xL - 35.5, xL - 6, -210, -67, 141, 244), "rev_black", 13, "REV-31-1153", kind="electronics")
    add("S13_expansion_hub_label", box(xL - 36.1, xL - 35.5, -200, -77, 206, 236), "rev_orange", 13, None, kind="decal")
    # Аккумулятор goBILDA 3100-0012-0020 (225 x 44.3 x 45.8)
    add("S13_battery", box(xL - 46, xL - 1, -212, 13, 93, 137.3), "battery", 13, "3100-0012-0020", kind="electronics")
    # Выключатель Floodgate 3103-0005-0001 — слева сзади вверху (доступен, вдали от механизмов)
    add("S13_power_switch", box(xL - 28, xL - 1, -205, -159, 262, 305), "red", 13, "3103-0005-0001", kind="electronics")
    # Limelight 3A (72.8 x 48.8 x 16.8) — справа сзади вверху, смотрит назад, наклон 20°
    ll = box(-36.4, 36.4, -8.4, 8.4, -24.4, 24.4).rotate((0, 0, 0), (1, 0, 0), -20)
    ll = ll.translate((xR + 50, -198, 270))
    add("S13_limelight", ll, "black", 13, "3122-0002-0001", kind="electronics")
    add("S13_limelight_lens", cyl_y(7, -210, -205, xR + 50, 270).rotate((xR + 50, -198, 270), (xR + 51, -198, 270), -20),
        "lens", 13, None, kind="decal")
    add("S13_limelight_mount", box(xR, xR + 13.6, -192, -170, 236, 300).union(box(xR, xR + 50, -192, -186, 236, 250)),
        "print", 13, "PRINT-LL-MOUNT")
    # Датчик цвета REV V3 (41.7 x 17 x 15) — на левой стенке воронки, у шара №4
    sens = on_ramp(box(-LANE_HALF - 1.5 - 15.5, -LANE_HALF - 1.5 - 0.5, 172 - 20.85, 172 + 20.85, 10, 27))
    add("S13_color_sensor", sens, "rev_black", 13, "REV-31-1557", kind="electronics",
        note="смотрит в дорожку через окно 20x12 мм в левой стенке")


# ---------------------------------------------------------------- 9. ТАБЛИЧКИ, МЯЧИ
def build_signs_and_balls():
    xL, xR = -PL_X - PL_T, PL_X + PL_T
    for side, sx, y0 in (("L", -1, 5.0), ("R", 1, 47.0)):
        x0 = xR + 24 if sx > 0 else xL - 27
        plate = box(x0, x0 + 3, y0, y0 + 165, 238, 302)
        add(f"S15_sign_{side}", plate, "red", 15, "PRINT-SIGN", note="2 стороны: красная/синяя")
        try:
            txt = cq.Workplane("YZ").text(TEAM_NUMBER, 50, 1.0, fontPath=FONT, halign="center", valign="center")
            if sx < 0:
                txt = txt.mirror("YZ")
                txt = cq.Workplane("YZ").text(TEAM_NUMBER, 50, 1.0, fontPath=FONT, halign="center",
                                              valign="center").rotate((0, 0, 0), (0, 0, 1), 180)
            txt = txt.translate(((x0 + 3) if sx > 0 else x0, y0 + 82.5, 270))
            add(f"S15_sign_{side}_number", txt, "white", 15, None, kind="decal")
        except Exception as e:  # шрифт недоступен — без цифр
            print("text skipped:", e, file=sys.stderr)
        for k, yy in enumerate((y0 + 10, y0 + 155)):
            a0, a1 = (xR, x0) if sx > 0 else (x0 + 3, xL)
            add(f"S15_sign_{side}_standoff{k}", cyl_x(3.0, a0, a1, yy, 270), "alu", 15, "1501-0006-0240")
    f_reach, s_ball1, s_finger, pivot = gate_geometry()
    for k in range(4):
        y, z = ramp_pt(s_ball1 + 71.1 * k, BALL_R)
        add(f"S15_pollen_{k + 1}", cq.Workplane("XY").sphere(BALL_R).translate((0, y, z)), "pollen", 15,
            "POLLEN", kind="ball")


# ---------------------------------------------------------------- сборка
STEPS = [
    (1, "Рама шасси Strafer"),
    (2, "Приводные модули"),
    (3, "Колёса mecanum"),
    (4, "Боковые пластины: сверловка и подшипники"),
    (5, "Пластины на раму + стяжки"),
    (6, "Широкая рампа и воронка"),
    (7, "Узкая рампа, капот, стенки дорожки"),
    (8, "Конвейер R1–R3"),
    (9, "Интейк FR и его мотор"),
    (10, "Мотор конвейера"),
    (11, "Флайвил и его мотор"),
    (12, "Шлюз (gate)"),
    (13, "Электроника"),
    (14, "Проводка"),
    (15, "Таблички номера, загрузка POLLEN"),
]


def build_all():
    build_chassis()
    build_side_plates()
    build_ramp()
    build_conveyor()
    build_intake()
    build_conveyor_motor()
    build_flywheel()
    build_gate()
    build_electronics()
    build_signs_and_balls()


def geometry_report():
    f_reach, s_ball1, s_finger, pivot = gate_geometry()

    def window(p, r):
        nrm = dist_to_ramp(p)
        c = r + BALL_R
        half = math.sqrt(max(0, c ** 2 - (nrm - BALL_R) ** 2))
        return nrm, s_of(p[0] - nrm * N[0]), half, c - (nrm - BALL_R)

    rep = {}
    for nm, p, r in (("FW", FW, R_GECKO96), ("R3", R3, R_GECKO48), ("R2", R2, R_GECKO48),
                     ("R1", R1, R_GECKO48), ("FR", FR, R_GECKO72)):
        nrm, sf, half, squeeze = window(p, r)
        rep[nm] = dict(center=p, normal=round(nrm, 2), foot_s=round(sf, 1), window=[round(sf - half, 1), round(sf + half, 1)],
                       max_squeeze_mm=round(squeeze, 1))
    # захват мяча на полу передним валиком
    dz = FR[1] - BALL_R
    reach = math.sqrt((R_GECKO72 + BALL_R) ** 2 - dz ** 2)
    rep["FR_floor"] = dict(grab_ball_center_y=round(FR[0] + reach, 1), squeeze_on_floor=round(R_GECKO72 + BALL_R - dz, 1))
    rep["gate"] = dict(s_ball1=round(s_ball1, 1), s_finger=round(s_finger, 1), pivot=[round(v, 1) for v in pivot])
    balls = [round(s_ball1 + 71.1 * k, 1) for k in range(4)]
    rep["balls_s"] = balls
    rep["lip_s"] = round(S_LIP, 1)
    rep["capacity_free_mm_after_4"] = round(S_LIP - (balls[-1] + BALL_R), 1)
    a_exit = -90.0 - EXIT_DEG
    ex = (FW[0] + (HOOD_R - BALL_R) * math.cos(math.radians(a_exit)),
          FW[1] + (HOOD_R - BALL_R) * math.sin(math.radians(a_exit)))
    rep["exit"] = dict(point=[round(v, 1) for v in ex], angle_deg=EXIT_DEG, direction="назад-вверх")
    # непрерывность «окон» захвата
    seq = ["FW", "R3", "R2", "R1", "FR"]
    gaps = []
    for a, b in zip(seq, seq[1:]):
        gaps.append(dict(between=f"{a}-{b}", overlap_mm=round(rep[a]["window"][1] - rep[b]["window"][0], 1)))
    rep["window_overlaps"] = gaps
    # межцентровые расстояния ремней
    def cd(a, b):
        return round(math.hypot(a[0] - b[0], a[1] - b[1]), 2)
    rep["belts"] = {
        "intake  M_FR-FR (GT2 264, 20T/20T)": cd(M_FR, FR),
        "R1-R2 (GT2 184)": cd(R1, R2),
        "R2-R3 (GT2 184)": cd(R2, R3),
        "conveyor M_CV-R1 (GT2 264)": cd(M_CV, R1),
        "flywheel M_FW-FW (GT2 232)": cd(M_FW, FW),
    }
    grid_bad = [n for n, (y, z) in dict(FR=FR, R1=R1, R2=R2, R3=R3, FW=FW, M_FR=M_FR, M_CV=M_CV, M_FW=M_FW, SUP1=SUP1,
                SUP2=SUP2, HOOD_S1=HOOD_S1, HOOD_S2=HOOD_S2, SERVO_S=SERVO_S, TOP_F=TOP_F, TOP_R=TOP_R).items()
                if (y % 8) or (z % 8) or not (PL_Y0 < y < PL_Y1) or not (PL_Z0 < z < PL_Z1)]
    rep["off_grid"] = grid_bad
    rep["gaps"] = {"FW-R3_surface_gap": round(cd(FW, R3) - R_GECKO96 - R_GECKO48, 2),
                   "FR-R1_surface_gap": round(cd(FR, R1) - R_GECKO72 - R_GECKO48, 2)}
    return rep


def main():
    os.makedirs(OUT, exist_ok=True)
    build_all()
    assy = cq.Assembly(name="SHMEL_FTC_BIOBUZZ")
    meta = []
    for p in PARTS:
        assy.add(p["shape"], name=p["name"], color=cq.Color(*p["color"]))
        bb = p["shape"].BoundingBox()
        meta.append(dict(name=p["name"], step=p["step"], sku=p["sku"], kind=p["kind"], note=p["note"],
                         color=p["color"], bbox=[round(v, 2) for v in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)]))
    assy.export(os.path.join(OUT, "shmel.step"))
    assy.export(os.path.join(OUT, "shmel.glb"), tolerance=0.25, angularTolerance=0.3)
    rep = geometry_report()
    json.dump(dict(parts=meta, steps=STEPS, geometry=rep,
                   drill={k: [dict(name=n, y=v[0], z=v[1], col=int((v[0] - PL_Y0 - 4) / 8) + 1,
                                   row=int((v[1] - PL_Z0 - 4) / 8) + 1) for n, v in lst] for k, lst in DRILL.items()},
                   params=dict(slope_deg=round(SLOPE_DEG, 3), c_ramp=C_RAMP, exit_deg=EXIT_DEG, hood_r=HOOD_R)),
              open(os.path.join(OUT, "parts.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print("parts:", len(PARTS))


if __name__ == "__main__":
    main()
