#!/usr/bin/env python3
"""
Детальная сборка «ШМЕЛЯ» из ОФИЦИАЛЬНЫХ STEP-моделей goBILDA и REV (см. vendor.py).

Положения валов, моторов и стяжек — те же параметры, что в robot.py (сетка 8 мм пластин 1116).
Каждая покупная деталь — настоящая геометрия производителя с её отверстиями; наши детали
(резаный поликарбонат, печатные кронштейны, ремни) — CadQuery.

Выход:
  out/shmel_detail.glb        — сцена glTF (Y-вверх), узлы "Sxx|имя|артикул" (экземпляры)
  out/shmel_detail.step       — STEP-сборка (XCAF, цвета, повторное использование деталей)
  out/instructions.json       — шаги сборки: детали, количество, векторы разнесения
  out/detail_rules.json       — габариты по реальной геометрии

Запуск:  python assembly.py [--no-step]
"""
import json
import math
import os
import struct
import sys
from collections import OrderedDict, defaultdict

import numpy as np
import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402
import robot as R  # noqa: E402
import vendor  # noqa: E402
from geom import M, rot_axis, rot_to  # noqa: E402

OUT = R.OUT
I3 = np.eye(3)
RZ = lambda d: rot_axis((0, 0, 1), d)  # noqa: E731
RY = lambda d: rot_axis((0, 1, 0), d)  # noqa: E731
RX = lambda d: rot_axis((1, 0, 0), d)  # noqa: E731
Y2X = RZ(-90)          # ось Y производителя -> +X робота
Z2X = RY(90)           # ось Z производителя -> +X робота
FLIPX = RZ(180)        # разворот оси X (X->-X, Y->-Y)

XO = R.PL_X + R.PL_T          # 134.5 — наружная грань пластины
XFL = XO + 1.0                # 135.5 — наружная грань фланца подшипника
XPUL = XFL + 1.0              # 136.5 — начало шкива (ступицей к пластине)
BELT_DX = 13.0                # середина зубчатого венца шкива от его торца

# =========================================================================== материалы
MATS = OrderedDict()


def mat(name, rgba, metal=0.0, rough=0.5):
    if name not in MATS:
        MATS[name] = dict(rgba=[float(c) for c in rgba], metal=metal, rough=rough)
    return name


def classify(rgba, name="", sku=""):
    """материал по цвету и имени детали"""
    n = (name or "").lower()
    if rgba is None:
        rgba = (0.7, 0.72, 0.75, 1)
    r, g, b, a = rgba
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    sat = max(r, g, b) - min(r, g, b)
    if a < 0.9:
        return mat(f"glass_{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}", rgba, 0.0, 0.08)
    if "label" in n and "5203" in n:
        return mat("yj_label", (1.0, 0.78, 0.0, 1), 0.0, 0.45)   # жёлтая этикетка Yellow Jacket
    if any(k in n for k in ("screw", "2800-", "locknut", "nut", "2812", "solid")) and lum < 0.2:
        return mat("black_oxide", (0.09, 0.09, 0.1, 1), 0.55, 0.4)
    if sat > 0.25:
        return mat(f"paint_{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}", rgba, 0.0, 0.45)
    if lum > 0.85:
        return mat("alu_clear", (0.86, 0.88, 0.91, 1), 0.85, 0.32)
    if lum > 0.55:
        return mat("steel", (0.72, 0.74, 0.77, 1), 0.9, 0.28)
    if lum > 0.3:
        return mat("dark_metal", (0.4, 0.41, 0.43, 1), 0.7, 0.35)
    if lum > 0.08:
        return mat("black_matte", (0.11, 0.11, 0.12, 1), 0.05, 0.6)
    return mat("black_rubber", (0.05, 0.05, 0.055, 1), 0.0, 0.75)


M_ALU = mat("alu_clear", (0.86, 0.88, 0.91, 1), 0.85, 0.32)
M_POLY = mat("polycarb", (0.78, 0.9, 1.0, 0.32), 0.0, 0.06)
M_PRINT = mat("petg_orange", (0.96, 0.42, 0.07, 1), 0.0, 0.55)
M_BELT = mat("belt", (0.06, 0.06, 0.065, 1), 0.0, 0.8)
M_STEEL = mat("steel", (0.72, 0.74, 0.77, 1), 0.9, 0.28)
M_RED = mat("sign_red", (0.72, 0.03, 0.05, 1), 0.0, 0.55)
M_BLUE = mat("sign_blue", (0.08, 0.26, 0.82, 1), 0.0, 0.5)
M_WHITE = mat("sign_white", (0.97, 0.97, 0.97, 1), 0.0, 0.5)
M_POLLEN = mat("pollen", (1.0, 0.84, 0.05, 1), 0.0, 0.45)
M_REVCASE = mat("rev_case", (0.13, 0.13, 0.14, 1), 0.0, 0.5)
M_REVTOP = mat("rev_top", (0.94, 0.4, 0.06, 1), 0.0, 0.5)
M_BATT = mat("battery_wrap", (0.07, 0.07, 0.08, 1), 0.0, 0.6)
M_GECKO_G = mat("gecko_green", (0.35, 0.72, 0.36, 1), 0.0, 0.7)
M_GECKO_B = mat("gecko_black", (0.08, 0.08, 0.085, 1), 0.0, 0.75)
M_YELLOW = mat("gobilda_yellow", (1.0, 0.76, 0.0, 1), 0.0, 0.45)
M_GEAR = mat("petg_amber", (0.98, 0.6, 0.1, 1), 0.0, 0.45)
M_ROOF = mat("petg_honey", (1.0, 0.78, 0.12, 1), 0.0, 0.5)

# =========================================================================== прототипы
PROTOS = OrderedDict()


class Proto:
    def __init__(self, key, shape, parts, sku=None, title=None):
        """parts: список (TopoDS_Shape солида, материал)"""
        self.key, self.shape, self.parts, self.sku, self.title = key, shape, parts, sku, title or sku


def compound(shapes):
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    c = TopoDS_Compound()
    b = BRep_Builder()
    b.MakeCompound(c)
    for s in shapes:
        b.Add(c, s)
    return c


DROP_NAMES = ("gearbox bearing", "encoder pins", "malepinheade")


def vendor_proto(key, sku, keep=None, color_override=None, mat_fn=None):
    """keep(i, meta) -> bool — какие тела оставить; color_override: материал для всех тел"""
    if key in PROTOS:
        return PROTOS[key]
    shape, meta = vendor.load(sku)
    sols = list(geom.solids(shape))
    parts = []
    for i, (s, m) in enumerate(zip(sols, meta["solids"])):
        nm = (m["name"] or "").lower()
        if any(d in nm for d in DROP_NAMES):
            continue
        if keep and not keep(i, m):
            continue
        if color_override:
            mt = color_override
        elif mat_fn:
            mt = mat_fn(i, m)
        else:
            mt = classify(m["color"], m["name"], sku)
        parts.append((s, mt))
    p = Proto(key, compound([s for s, _ in parts]), parts, sku)
    PROTOS[key] = p
    return p


def cq_proto(key, wp, material, sku=None, title=None):
    if key in PROTOS:
        return PROTOS[key]
    vals = wp.vals() if isinstance(wp, cq.Workplane) else [wp]
    sh = [v.wrapped for v in vals if isinstance(v, cq.Shape)]
    parts = [(s, material) for s in sh]
    p = Proto(key, compound(sh), parts, sku, title)
    PROTOS[key] = p
    return p


def motor_mat(i, m):
    n = (m["name"] or "").lower()
    if "label" in n:
        return mat("yj_label", (1.0, 0.78, 0.0, 1), 0.0, 0.45)
    if "body" in n or "shield" in n:
        return mat("motor_can", (0.66, 0.69, 0.72, 1), 0.8, 0.35)
    if "barrel" in n and "screw" not in n:
        return mat("black_matte", (0.11, 0.11, 0.12, 1), 0.05, 0.6)
    if "face" in n or "base" in n:
        return mat("motor_face", (0.6, 0.62, 0.65, 1), 0.85, 0.35)
    if "encoder cap" in n and "screw" not in n:
        return mat("black_matte", (0.11, 0.11, 0.12, 1), 0.05, 0.6)
    if "shaft" in n:
        return M_STEEL
    if "screw" in n:
        return mat("black_oxide", (0.09, 0.09, 0.1, 1), 0.55, 0.4)
    return classify(m["color"], m["name"])


def gecko_mat(green):
    def f(i, m):
        b = m["bbox"]
        big = max(b[3] - b[0], b[5] - b[2]) > 30
        return (M_GECKO_G if green else M_GECKO_B) if big else mat("gecko_core", (0.15, 0.15, 0.16, 1), 0.0, 0.6)
    return f


def rev_mat(i, m):
    b = m["bbox"]
    d = sorted([b[3] - b[0], b[4] - b[1], b[5] - b[2]])
    if d[2] > 120 and d[0] > 15:
        return M_REVCASE
    if d[2] > 120:
        return mat("rev_label", (0.2, 0.21, 0.23, 1), 0.0, 0.5)
    if d[2] > 60:
        return M_REVTOP
    return mat("connector", (0.88, 0.85, 0.78, 1), 0.0, 0.5)


# =========================================================================== экземпляры
INST = []


def place(proto, Mx, name, step, explode=(0, 0, 0), sku=None, group=None, label=True):
    INST.append(dict(proto=proto.key, M=np.array(Mx, float), name=name, step=step,
                     explode=[float(v) for v in explode], sku=sku or proto.sku, group=group or name,
                     label=label))


# ---------- канонические системы координат деталей (производитель -> «ось вдоль +X»)
C = {}


def canon(sku):
    """4x4: координаты производителя -> каноническая СК детали"""
    if sku in C:
        return C[sku]
    if sku in ("3613-4008-0048", "3632-0014-0072", "3613-0014-0096", "1611-0514-4008",
               "1906-0025-0032", "1501-0006-0240"):
        m = M(Y2X)
    elif sku == "3628-0032-0082":     # диск 6 мм, центрован
        m = M(t=(3.0, 0, 0)) @ M(Y2X)
    elif sku == "1309-0016-4008":     # буртик Ø14 на торце X=0, корпус в -X
        m = M(t=(4.4, 0, 0)) @ M(Z2X) @ M(t=(3.93, -17.67, 0))
    elif sku == "1313-1632-4008":     # фланец 32 мм на X=0, корпус в -X
        m = M(t=(-2.0, 0, 0)) @ M(Z2X)
    elif sku == "2923-1024-4008":
        m = M(Z2X) @ M(t=(-28.15, -23.8, -37.5))
    elif sku == "3422-4008-0020":     # ступица со стопорными винтами на X=0, фланец X=17.5
        m = M(t=(1.0, 0, 0)) @ M(Y2X) @ M(t=(37.0, 0, -14.11))
    elif sku in ("2106-4008-3120", "2106-4008-1440"):     # X 0..L, E-клипса у X≈4
        m = M(Y2X) @ M(t=(43.35, -23.1, -6.97))
    elif sku == "1516-4008-2640":
        m = M(Y2X)
    elif sku in ("5203-2402-0014", "5203-2402-0019"):   # вал +X (0..23.5), фланец на X=0, корпус в -X
        m = M(Y2X) @ M(t=(37.17, -101.91, 11.08))
    elif sku == "5203-2402-0001":
        m = M(Y2X) @ M(t=(37.17, -93.03, 11.08))
    elif sku.startswith("2800-0004"):  # головка (верх) на X=0, стержень в -X
        m = M(Z2X)
    elif sku == "2812-0004-0007":
        m = M(Y2X)
    else:
        m = np.eye(4)
    C[sku] = m
    return m


def axis_place(sku, x0, y, z, flip=False, spin=0.0):
    """деталь с осью вдоль X: каноническое X=0 -> x0; flip — ось в -X; spin — поворот вокруг оси"""
    m = M(rot_axis((1, 0, 0), spin)) @ canon(sku)
    if flip:
        m = M(FLIPX) @ m
    return M(t=(x0, y, z)) @ m


# =========================================================================== сборка
def build_chassis():
    """Strafer V7 одним STEP производителя, разбитый на узлы для шагов 1–3"""
    shape, meta = vendor.load("3209-0001-0007")
    sols = list(geom.solids(shape))
    Mch = M(t=(0, 0, R.AXLE_Z)) @ M(FLIPX)     # перед робота = открытая половина рамы Strafer
    groups = defaultdict(list)
    for i, (s, m) in enumerate(zip(sols, meta["solids"])):
        nm = (m["name"] or "")
        low = nm.lower()
        if low.startswith(("or", "ir")) and len(low) <= 3 or "gearbox bearing" in low:
            continue
        if low.startswith(("rollercore", "pin", "2824-0001-0021", "shim", "patch")) or "encoder pin" in low:
            continue           # скрытые внутренние тела (сердечники и оси роликов, шайбы, фиксатор резьбы)
        b = m["bbox"]
        cx, cy = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
        # координаты Strafer: X робота = -cx, Y робота = -cy
        rx, ry = -cx, -cy
        side = "R" if rx > 0 else "L"
        if abs(rx) > 184:
            g = f"wheel_{side}{'F' if ry > 0 else 'B'}"
        elif nm.startswith("1120-0017-0432"):
            g = f"rail_{side}"
        elif nm.startswith("1120-0010-0264"):
            g = "crossbeam_center" if abs(ry) < 60 else "crossbeam_rear"
        elif abs(abs(ry) - 168) < 30 and abs(rx) > 118:
            g = f"hubshaft_{side}{'F' if ry > 0 else 'B'}"
        elif nm.startswith("1201-0043-0002"):
            g = ("crossbeam_center" if abs(ry) < 60 else "crossbeam_rear") if abs(rx) < 133 else \
                f"motor_{side}{'F' if ry > 0 else 'B'}"
        elif abs(rx) > 133 and 15 < abs(ry) < 150:
            g = f"motor_{side}{'F' if ry > 0 else 'B'}"
        elif abs(rx) <= 133 and (abs(ry) < 60 or abs(ry) > 120):
            g = "crossbeam_center" if abs(ry) < 60 else "crossbeam_rear"
        else:
            g = f"rail_{side}"
        groups[g].append((s, m))
    step_of = lambda g: 1 if g.startswith(("rail", "hubshaft")) else 2 if g.startswith("crossbeam") else \
        3 if g.startswith("motor") else 4  # noqa: E731
    sku_of = {"rail": "1120-0017-0432", "crossbeam": "1120-0010-0264", "motor": "5203-2402-0019",
              "wheel": "3625-0202-0104", "hubshaft": "2110-0608-0002"}
    # пары, совпадающие поворотом на 180° вокруг вертикали: строим один прототип, второй — экземпляр
    twin = {"wheel_LB": "wheel_RF", "wheel_RB": "wheel_LF", "motor_LB": "motor_RF", "motor_RB": "motor_LF",
            "hubshaft_LB": "hubshaft_RF", "hubshaft_RB": "hubshaft_LF", "rail_R": "rail_L"}
    for g, lst in sorted(groups.items()):
        if g in twin and twin[g] in groups:
            continue
        parts = []
        for s, m in lst:
            mt = classify(m["color"], m["name"])
            if g.startswith("motor"):
                mt = motor_mat(0, m)
            if (m["name"] or "").startswith("PLATE"):
                mt = M_YELLOW
            parts.append((s, mt))
        p = Proto(f"strafer_{g}", compound([s for s, _ in parts]), parts, sku_of[g.split("_")[0]])
        PROTOS[p.key] = p
        kind = g.split("_")[0]
        side = g.split("_")[1] if "_" in g else ""
        ex = {"rail": (70 if side.startswith("R") else -70, 0, 0), "hubshaft": (0, 0, -60),
              "crossbeam": (0, 0, 90), "motor": (0, 0, -110),
              "wheel": (90 if side.startswith("R") else -90, 0, 0)}[kind]
        place(p, Mch, f"strafer_{g}", step_of(g), ex, group="strafer_" + kind)
        for g2, g1 in twin.items():
            if g1 == g and g2 in groups:
                side2 = g2.split("_")[1]
                ex2 = {"rail": (70 if side2.startswith("R") else -70, 0, 0), "hubshaft": (0, 0, -60),
                       "motor": (0, 0, -110), "wheel": (90 if side2.startswith("R") else -90, 0, 0)}[kind]
                place(p, Mch @ M(RZ(180)), f"strafer_{g2}", step_of(g2), ex2, group="strafer_" + kind)


def screw(sku, bear_pt, direction, name, step, explode):
    """винт: опорная поверхность головки в bear_pt, стержень по direction"""
    p = vendor_proto(f"v_{sku}", sku)
    d = np.array(direction, float)
    d /= np.linalg.norm(d)
    Rm = rot_to((-1, 0, 0), d)
    place(p, M(t=bear_pt) @ M(Rm) @ M(t=(4.0, 0, 0)) @ canon(sku), name, step, explode, sku=sku,
          group=f"screw_{sku}_{step}")


def nut(face_pt, direction, name, step, explode):
    """гайка с нейлоновой вставкой: опорный торец в face_pt, ось по direction (наружу от детали)"""
    p = vendor_proto("v_2812-0004-0007", "2812-0004-0007")
    d = np.array(direction, float)
    Rm = rot_to((1, 0, 0), d / np.linalg.norm(d))
    place(p, M(t=face_pt) @ M(Rm) @ canon("2812-0004-0007"), name, step, explode, sku="2812-0004-0007",
          group=f"nut_{step}")


def plate_trsf(side):
    Rm = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)
    x0 = R.PL_X if side == "R" else -R.PL_X - R.PL_T
    return M(Rm, (x0, R.PL_Y0 + 4, R.PL_Z0 + 4))


def build_plates():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    for side in ("L", "R"):
        shape, meta = vendor.load("1116-0232-0424")
        s = list(geom.solids(shape))[0]
        cut = None
        for nm, (y, z) in R.DRILL[side]:
            # координаты производителя: x = z - 80, z = y + 208
            c = cq.Workplane("XZ").center(z - (R.PL_Z0 + 4), y - (R.PL_Y0 + 4)).circle(7.0).extrude(-4).translate((0, -0.5, 0))
            cut = c if cut is None else cut.union(c)
        # v3: отпилить 2 верхних ряда (верх пластины 308 -> 292); производитель: x = z - 80
        trim = cq.Workplane("XY").box(40, 30, 460, centered=False).translate((R.PLATE_TOP - 80.0, -15, -20))
        cut = cut.union(trim)
        s2 = BRepAlgoAPI_Cut(s, cut.val().wrapped).Shape()
        p = Proto(f"plate_{side}", compound([s2]), [(s2, M_ALU)], "1116-0232-0424",
                  "Пластина 1116-0232-0424 (рассверлена и укорочена)")
        PROTOS[p.key] = p
        place(p, plate_trsf(side), f"side_plate_{side}", 6, (0, 0, 140), group=f"plate_{side}")
    # подшипники (шаг 7)
    for side, sx in (("L", -1), ("R", 1)):
        for nm, (y, z) in R.DRILL[side]:
            if nm.startswith("M_"):
                continue
            bp = vendor_proto("v_1611", "1611-0514-4008")
            x0 = (XO - 4.0) if sx > 0 else -(XO - 4.0)
            place(bp, axis_place("1611-0514-4008", x0, y, z, flip=sx < 0), f"bearing_{side}_{nm}", 7,
                  (sx * 60, 0, 0), sku="1611-0514-4008", group="bearing")


BRACKETS = [  # (имя, y0, y1, отверстия в пластине [(Y,Z)], отверстия в раме [Y]) — в свободных зонах рамы
    ("rear", -212.0, -196.0, [(-208.0, 88.0), (-200.0, 96.0)], [-208.0, -200.0]),
    ("mid", -12.0, 12.0, [(0.0, 88.0), (0.0, 96.0)], [-8.0, 8.0]),
    ("front", 196.0, 212.0, [(200.0, 88.0), (208.0, 96.0)], [200.0, 208.0]),
]


def bracket_shape(side, y0, y1, pholes, rholes):
    """печатный уголок пластина->рама (PETG, 5 мм): отверстия в пластине на рядах Z=88/96,
    в полке рамы — X=148 (сетка 8 мм рамы Strafer)"""
    sx = 1 if side == "R" else -1
    xa = XO
    w = y1 - y0
    v = cq.Workplane("XY").box(5, w, 28, centered=False).translate((0, y0, 0))
    h = cq.Workplane("XY").box(20, w, 4, centered=False).translate((0, y0, 0))
    b = v.union(h)
    for gy in (y0 + 1, y1 - 5):
        g = cq.Workplane("XZ").polyline([(0, 4), (12, 4), (0, 20)]).close().extrude(-4).translate((0, gy, 0))
        b = b.union(g)
    for (yy, zz) in pholes:
        b = b.cut(cq.Workplane("YZ").center(yy, zz - R.RAIL_Z1).circle(2.1).extrude(20).translate((-1, 0, 0)))
    for yy in rholes:
        b = b.cut(cq.Workplane("XY").center(148 - xa, yy).circle(2.1).extrude(10).translate((0, 0, -1)))
    b = b.translate((xa, 0, R.RAIL_Z1))
    if sx < 0:
        b = b.mirror("YZ")
    return b


def build_brackets_and_standoffs():
    for side, sx in (("L", -1), ("R", 1)):
        for i, (bn, y0, y1, ph, rh) in enumerate(BRACKETS):
            p = cq_proto(f"bracket_{side}_{bn}", bracket_shape(side, y0, y1, ph, rh), M_PRINT, "PRINT-PLATE-BRACKET",
                         "Уголок пластины (печать)")
            place(p, np.eye(4), f"bracket_{side}_{bn}", 6, (sx * 50, 0, 30), group="bracket")
            for (yy, zz) in ph:   # винт изнутри робота сквозь пластину и уголок, гайка снаружи
                screw("2800-0004-0010", (sx * R.PL_X, yy, zz), (sx, 0, 0), f"scr_br_{side}_{bn}_{int(yy)}_{int(zz)}", 6,
                      (-sx * 40, 0, 0))
                nut((sx * (XO + 5), yy, zz), (sx, 0, 0), f"nut_br_{side}_{bn}_{int(yy)}_{int(zz)}", 6, (sx * 40, 0, 0))
            for yy in rh:         # винт сверху в полку рамы, гайка внутри рамы (снизу)
                screw("2800-0004-0010", (sx * 148, yy, R.RAIL_Z1 + 4), (0, 0, -1), f"scr_rail_{side}_{bn}_{int(yy)}", 6,
                      (0, 0, 40))
                nut((sx * 148, yy, R.RAIL_Z1 - 2.5), (0, 0, -1), f"nut_rail_{side}_{bn}_{int(yy)}", 6, (0, 0, -30))
    # стяжки REX 264 (шаг 9) и их винты
    sp = vendor_proto("v_1516", "1516-4008-2640")
    for nm, p, st in (("top_front", R.TOP_F, 8), ("top_rear", R.TOP_R, 8)):
        place(sp, axis_place("1516-4008-2640", -R.PL_X, p[0], p[1]), f"standoff_{nm}", st, (0, 0, 70),
              sku="1516-4008-2640", group=f"standoff_{st}")
        for sx in (-1, 1):
            screw("2800-0004-0008", (sx * XO, p[0], p[1]), (-sx, 0, 0), f"scr_so_{nm}_{sx}", st, (sx * 40, 0, 70))


# ---------------------------------------------------------------- рампа (поликарбонат производителя)
def ramp_M():
    """локальная СК рампы (x, s, w) -> робот"""
    Dy, Dz = R.D
    Ny, Nz = R.N
    m = np.eye(4)
    m[:3, :3] = [[1, 0, 0], [0, Dy, Ny], [0, Dz, Nz]]
    m[:3, 3] = (0, R.FW_FOOT[0], R.FW_FOOT[1])
    return m


def poly_piece(key, sku, x0, x1, z0, z1, extra_cut=None, title=None):
    """вырезать кусок из листа производителя (X — ширина, Z — длина, Y — толщина)"""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut
    shape, meta = vendor.load(sku)
    s = list(geom.solids(shape))[0]
    box = cq.Workplane("XY").box(x1 - x0, 10, z1 - z0, centered=False).translate((x0, -5, z0))
    c = BRepAlgoAPI_Common(s, box.val().wrapped).Shape()
    if extra_cut is not None:
        c = BRepAlgoAPI_Cut(c, extra_cut.val().wrapped).Shape()
    p = Proto(key, compound([c]), [(c, M_POLY)], sku, title)
    PROTOS[p.key] = p
    return p


def build_ramp():
    """v3: короткая широкая рампа (губа -> колено у R1) + воронка + держатели губы"""
    RM = ramp_M()
    s_top = R.s_of(R.R1[0] - (R.WRAP_R + R.BALL_R) * R.N[0])        # конец прямой рампы (касание пути вокруг R1)
    L = R.S_LIP - s_top
    wide = poly_piece("ramp_wide", "1117-0216-0352", -4, 212, -4, -4 + L, title=f"Широкая рампа 216×{L:.0f}")
    Mv = np.eye(4)
    Mv[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    Mv[:3, 3] = (-104.0, R.S_LIP - 4.0, -3.0)
    place(wide, RM @ Mv, "ramp_wide", 9, (0, 0, 120), group="ramp_wide")
    for side, sx in (("L", -1), ("R", 1)):
        p = cq_proto(f"lip_hanger_{side}", lip_hanger(side), M_PRINT, "PRINT-LIP-HANGER", "Держатель губы (печать)")
        place(p, np.eye(4), f"lip_hanger_{side}", 9, (sx * 60, 0, 0), group="lip_hanger")
        for zz in (44.0, 60.0):
            screw("2800-0004-0010", (sx * (R.RAIL_X_IN - 6), 144.0, zz), (sx, 0, 0), f"scr_lh_{side}_{int(zz)}", 9,
                  (-sx * 40, 0, 0))
    for side, sx in (("L", -1), ("R", 1)):
        p0 = np.array([sx * (R.LANE_HALF + 0.75), s_top + 2])
        p1 = np.array([sx * (R.WIDE_HALF - 0.75), R.S_LIP - 3])
        Lw = float(np.linalg.norm(p1 - p0))
        piece = poly_piece(f"funnel_wall_{side}", "1117-0040-0352", -4, 36, -4, -4 + Lw,
                           title=f"Стенка воронки {Lw:.0f} мм")
        Mw = np.eye(4)
        Mw[:3, :3] = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]
        Mw[:3, 3] = (-0.75, 4.0, 4.0 - 1.5)
        ang = math.degrees(math.atan2(p1[0] - p0[0], p1[1] - p0[1]))
        place(piece, RM @ M(t=(p0[0], p0[1], 0)) @ M(rot_axis((0, 0, 1), -ang)) @ Mw, f"funnel_wall_{side}", 9,
              (sx * 50, 0, 60), group="funnel_wall")


def chute_shape():
    """печатное колено: дно по дуге вокруг R1 (путь центра мяча — радиус WRAP_R) -> вертикальная задняя стенка"""
    cy, cz = R.R1
    rf = R.WRAP_R + R.BALL_R
    a_in = 360.0 + math.degrees(math.atan2(-R.N[1], -R.N[0]))      # 243.4° — начало обхвата

    def arc(r, n=40):
        return [(cy + r * math.cos(math.radians(180.0 + (a_in - 180.0) * k / n)),
                 cz + r * math.sin(math.radians(180.0 + (a_in - 180.0) * k / n))) for k in range(n + 1)]
    y_back, top = cy - rf, R.DECK_Z[0]
    floor = cq.Workplane("YZ").polyline([(y_back - 3, top)] + arc(rf + 3) + arc(rf)[::-1] + [(y_back, top)]).close() \
        .extrude(2 * R.LANE_HALF + 6).translate((-R.LANE_HALF - 3, 0, 0))
    side = [(y_back - 3, top), (cy - 31.0, top)] + arc(31.0) + arc(rf + 3)[::-1]
    sh = floor
    for x0 in (R.LANE_HALF, -R.LANE_HALF - 3):
        sh = sh.union(cq.Workplane("YZ").polyline(side).close().extrude(3).translate((x0, 0, 0)))
    fl = cq.Workplane("XY").box(152, 14, 4, centered=False).translate((-76, y_back - 3, top - 4))
    for xx in (-70.0, 70.0):
        fl = fl.cut(cq.Workplane("XY").center(xx, y_back + 4).circle(2.1).extrude(10).translate((0, 0, top - 6)))
    sh = sh.union(fl)
    b2 = ball_pos(2)
    sh = sh.cut(cq.Workplane("YZ").center(b2[1], b2[2]).rect(16, 10).extrude(10).translate((-R.LANE_HALF - 5, 0, 0)))
    return sh


def ball_pos(k):
    """центры мячей при полной загрузке (4 шт.): №1 в турели над шлюзом, №2 на ролике R1, №3 на рампе, №4 у интейка"""
    cy, cz = R.R1
    if k == 1:
        return (0.0, R.TURRET_Y, R.BALL1_Z)
    vert = R.BALL1_Z - cz                                   # вертикальный участок от конца обхвата до мяча №1
    a2 = 180.0 + math.degrees((71.1 - vert) / R.WRAP_R)
    if k == 2:
        return (0.0, cy + R.WRAP_R * math.cos(math.radians(a2)), cz + R.WRAP_R * math.sin(math.radians(a2)))
    a_in = 360.0 + math.degrees(math.atan2(-R.N[1], -R.N[0]))   # 243.4°
    rest = 71.1 - math.radians(a_in - a2) * R.WRAP_R          # остаток пути от точки касания вниз по рампе
    s_t = R.s_of(cy - R.WRAP_R * R.N[0] - R.BALL_R * R.N[0])
    s = s_t + rest + (k - 3) * 71.1
    y, z = R.ramp_pt(s, R.BALL_R)
    return (0.0, y, z)


def build_chute():
    p = cq_proto("chute", chute_shape(), M_PRINT, "PRINT-CHUTE", "Колено подачи (печать)")
    place(p, np.eye(4), "chute", 10, (0, 0, -60))

def lip_hanger(side):
    sx = 1 if side == "R" else -1
    s_h = R.s_of(144.0)
    hx0, hx1 = R.WIDE_HALF - 14, R.RAIL_X_IN
    pad = R.on_ramp(R.box(hx0, hx1, s_h - 14, s_h + 14, -2 * R.POLY_T - 6, -2 * R.POLY_T))
    y, zr = R.ramp_pt(s_h, -2 * R.POLY_T - 6)
    leg = R.box(R.RAIL_X_IN - 6, R.RAIL_X_IN, 144 - 12, 144 + 12, zr - 2, 68)
    sh = pad.union(leg)
    for zz in (44, 60):
        sh = sh.cut(cq.Workplane("YZ").center(144, zz).circle(2.1).extrude(10).translate((R.RAIL_X_IN - 8, 0, 0)))
    if sx < 0:
        sh = sh.mirror("YZ")
    return sh


# ---------------------------------------------------------------- валы, ролики, ремни
def shaft(name, y, z, step, mode, explode_dir):
    """mode: 'clip_left' (E-клипса слева, длинный конец справа), 'clip_right', 'center' (без клипсы)"""
    if mode == "center":
        p = vendor_proto("v_shaft_noclip", "2106-4008-3120", keep=lambda i, m: "e-clip" not in m["name"].lower())
        x0 = -312.7 / 2
        place(p, axis_place("2106-4008-3120", x0, y, z), name, step, (explode_dir * 220, 0, 0), sku="2106-4008-3120")
    else:
        p = vendor_proto("v_shaft", "2106-4008-3120")
        clip_in = 4.3         # от торца вала до внутренней стороны E-клипсы
        if mode == "clip_left":
            x0 = -(XFL + 0.2) - clip_in
            place(p, axis_place("2106-4008-3120", x0, y, z), name, step, (explode_dir * 220, 0, 0), sku="2106-4008-3120")
        else:
            x0 = (XFL + 0.2) + clip_in
            place(p, axis_place("2106-4008-3120", x0, y, z, flip=True), name, step, (explode_dir * 220, 0, 0),
                  sku="2106-4008-3120")


def pulley(name, side, y, z, step, explode):
    p = vendor_proto("v_pulley", "3422-4008-0020")
    if side == "R":
        place(p, axis_place("3422-4008-0020", XPUL, y, z), name, step, explode, sku="3422-4008-0020", group=f"pulley_{step}")
    else:
        place(p, axis_place("3422-4008-0020", -XPUL, y, z, flip=True), name, step, explode, sku="3422-4008-0020",
              group=f"pulley_{step}")


def belt(name, side, p1, p2, step, sku, explode):
    xc = (XPUL + BELT_DX) if side == "R" else -(XPUL + BELT_DX)
    sh = R.belt_x(p1, R.GT2_20T_PD / 2, p2, R.GT2_20T_PD / 2, xc - 3.0)
    pr = cq_proto(f"belt_{name}", sh, M_BELT, sku, f"Ремень GT2 {sku[-3:]} мм")
    place(pr, np.eye(4), f"belt_{name}", step, explode, sku=sku, group=f"belt_{step}")


def build_conveyor():
    """v3: один ролик R1 — мяч огибает его снизу и уходит вертикально вверх в турель"""
    g48 = vendor_proto("v_gecko48", "3613-4008-0048", mat_fn=gecko_mat(True))
    col = vendor_proto("v_collar", "2923-1024-4008")
    shaft("shaft_R1", R.R1[0], R.R1[1], 11, "center", -1)
    wheels = (-14, 14)
    for i, xc in enumerate(wheels):
        place(g48, axis_place("3613-4008-0048", xc, R.R1[0], R.R1[1]), f"gecko48_R1_{i}", 11, (0, 0, 60),
              sku="3613-4008-0048", group="gecko48")
    for j, c0 in enumerate((wheels[0] - 8 - 5.6, 0.0, wheels[1] + 8 + 5.6)):
        place(col, axis_place("2923-1024-4008", c0, R.R1[0], R.R1[1]), f"collar_R1_{j}", 11, (0, 0, 45),
              sku="2923-1024-4008", group="collar")


def motor(name, sku, side, y, z, step, explode):
    p = vendor_proto(f"v_{sku}", sku, mat_fn=motor_mat)
    # фланец мотора к ВНУТРЕННЕЙ грани пластины, вал наружу
    if side == "R":
        Mm = M(t=(R.PL_X, y, z)) @ canon(sku)
        d = 1
    else:
        Mm = M(t=(-R.PL_X, y, z)) @ M(FLIPX) @ canon(sku)
        d = -1
    place(p, Mm, name, step, explode, sku=sku)
    for k, (dy, dz) in enumerate(((8, 8), (8, -8), (-8, 8), (-8, -8))):
        screw("2800-0004-0008", (d * XO, y + dy, z + dz), (-d, 0, 0), f"scr_{name}_{k}", step, (d * 45, 0, 0))


def wheel_on_hub(gsku, hub_sku, xc, y, z, hub_side, name, step, explode, mat_fn=None, spin=0.0,
                 pattern="16", screw_sku="2800-0004-0030"):
    """колесо с отверстием 14 мм на ступице: ступица со стороны hub_side (+1/-1),
    винты — с противоположной стороны, сквозь колесо в резьбу ступицы"""
    g = vendor_proto(f"v_{gsku}", gsku, mat_fn=mat_fn)
    h = vendor_proto(f"v_{hub_sku}", hub_sku)
    half = 3.0 if gsku == "3628-0032-0082" else 12.0
    place(g, axis_place(gsku, xc, y, z, spin=spin), name, step, explode, sku=gsku)
    face = xc + hub_side * half
    place(h, axis_place(hub_sku, face, y, z, flip=hub_side > 0), f"{name}_hub", step, explode, sku=hub_sku)
    hx = -hub_side
    q = 8.0 if pattern == "16" else 16.0
    for k, (dy, dz) in enumerate(((q, q), (q, -q), (-q, q), (-q, -q))):
        screw(screw_sku, (xc + hx * half, y + dy, z + dz), (hub_side, 0, 0), f"scr_{name}_{k}", step,
              (explode[0] + hx * 40, explode[1], explode[2]))


def build_intake():
    shaft("shaft_FR", R.FR[0], R.FR[1], 12, "clip_right", -1)
    for i, xc in enumerate((-100, -60, -20, 20, 60, 100)):
        hs = 1 if xc > 0 else -1
        wheel_on_hub("3632-0014-0072", "1309-0016-4008", xc, R.FR[0], R.FR[1], hs, f"gecko72_FR_{i}", 12, (0, 40, 40),
                     mat_fn=gecko_mat(False))


def build_conveyor_motor():
    """v3: один мотор 435 об/мин крутит R1 (ремень 360 справа), R1 — интейк FR (ремень 184 слева)"""
    motor("motor_intake", "5203-2402-0014", "R", R.M_IN[0], R.M_IN[1], 13, (-110, 0, 0))
    pulley("pulley_motor_IN", "R", R.M_IN[0], R.M_IN[1], 13, (50, 0, 0))
    pulley("pulley_R1_R", "R", R.R1[0], R.R1[1], 13, (50, 0, 0))
    belt("motor_R1", "R", R.M_IN, R.R1, 13, "3423-0006-0360", (90, 0, 0))
    pulley("pulley_R1_L", "L", R.R1[0], R.R1[1], 13, (-50, 0, 0))
    pulley("pulley_FR_L", "L", R.FR[0], R.FR[1], 13, (-50, 0, 0))
    belt("R1_FR", "L", R.R1, R.FR, 13, "3423-0006-0184", (-90, 0, 0))


# ================================================================ v3: ТУРЕЛЬ
def T(u, v, z):
    """СК турели (u — вдоль выстрела = назад робота, v — вправо) -> робот, турель в нулевом положении"""
    return (v, R.TURRET_Y - u, z)


def gear_ring(z0, h):
    """зубчатый венец MOD 0.8, 190 зубьев (упрощённый трапециевидный профиль)"""
    n, m = R.RING_T, R.RING_MOD
    rp = n * m / 2
    ra, rf = rp + m, rp - 1.25 * m
    pts = []
    for k in range(n):
        a0 = 2 * math.pi * k / n
        p = 2 * math.pi / n
        for frac, r in ((0.0, rf), (0.22, rf), (0.34, ra), (0.66, ra), (0.78, rf)):
            a = a0 + frac * p
            pts.append((r * math.cos(a), r * math.sin(a)))
    return cq.Workplane("XY").polyline(pts).close().extrude(h).translate((0, R.TURRET_Y, z0))


def turret_servo_pos():
    a = math.radians(-30.0)
    return (R.GEAR_CD * math.cos(a), R.TURRET_Y + R.GEAR_CD * math.sin(a))


def deck_shape():
    z0, z1 = R.DECK_Z
    ty = R.TURRET_Y
    d = cq.Workplane("XY").box(210, 176, z1 - z0, centered=False).translate((-105, -16, z0))
    d = d.cut(cq.Workplane("XY").center(0, ty).circle(66.0).extrude(20).translate((0, 0, z0 - 5)))
    d = d.cut(cq.Workplane("XY").box(64, 44, 20, centered=False).translate((-32, 100, z0 - 5)))      # окно над R1
    ring = cq.Workplane("XY").center(0, ty).circle(78.0).circle(71.6).extrude(6).translate((0, 0, z1))
    d = d.union(ring)
    sx, sy = turret_servo_pos()
    cut = cq.Workplane("XY").box(42, 22, 30).rotate((0, 0, 0), (0, 0, 1), -120).translate((0, 0, 0))
    c0 = np.array([sx, sy]) + 10.0 * np.array([-0.5, -0.866])
    d = d.cut(cut.translate((c0[0], c0[1], z0 + 3)))
    for (xx, yy) in ((-97, 0), (-97, 144), (97, 144), (97, 40), (-70, R.R1[0] - R.WRAP_R - R.BALL_R + 4),
                     (70, R.R1[0] - R.WRAP_R - R.BALL_R + 4)):
        d = d.cut(cq.Workplane("XY").center(xx, yy).circle(2.1).extrude(20).translate((0, 0, z0 - 5)))
    return d


def deck_bracket(side, yy):
    """уголок плита турели -> боковая пластина (печать): 2 винта в сетку пластины, 1 — в плиту"""
    sx = 1 if side == "R" else -1
    z0 = R.DECK_Z[0]
    xin = 100.0 if sx > 0 else 100.0
    v = cq.Workplane("XY").box(4, 20, 30, centered=False).translate((R.PL_X - 4, yy - 10, z0 - 22))
    h = cq.Workplane("XY").box(R.PL_X - xin + 8, 20, 4, centered=False).translate((xin - 8, yy - 10, z0 - 4))
    b = v.union(h)
    for zz in (144.0, 136.0):
        b = b.cut(cq.Workplane("YZ").center(yy, zz).circle(2.1).extrude(10).translate((R.PL_X - 6, 0, 0)))
    b = b.cut(cq.Workplane("XY").center(xin - 3, yy).circle(2.1).extrude(10).translate((0, 0, z0 - 6)))
    if sx < 0:
        b = b.mirror("YZ")
    return b


def build_turret_deck():
    st = 14
    dk = cq_proto("turret_deck", deck_shape(), M_PRINT, "PRINT-TURRET-DECK", "Плита турели (печать)")
    place(dk, np.eye(4), "turret_deck", st, (0, 0, 80))
    for side, sx in (("L", -1), ("R", 1)):
        for yy in ((0.0, 144.0) if sx < 0 else (40.0, 144.0)):
            p = cq_proto(f"deck_bracket_{side}_{int(yy)}", deck_bracket(side, yy), M_PRINT, "PRINT-DECK-BRACKET",
                         "Уголок плиты турели (печать)")
            place(p, np.eye(4), f"deck_bracket_{side}_{int(yy)}", st, (sx * 50, 0, 40), group="deck_bracket")
            for zz in (144.0, 136.0):
                screw("2800-0004-0010", (sx * XO, yy, zz), (-sx, 0, 0), f"scr_db_{side}_{int(yy)}_{int(zz)}", st,
                      (sx * 40, 0, 0))
    br = vendor_proto("v_1600", "1600-0001-0120")
    place(br, M(t=(0, R.TURRET_Y, R.BEARING_Z[0])), "turret_bearing", st, (0, 0, 60), sku="1600-0001-0120")
    # серва поворота: вал вверх, латунная шестерня 48 зубьев в зацеплении с венцом
    sx_, sy_ = turret_servo_pos()
    sv = vendor_proto("v_servo", "2000-0025-0003")
    Rz = rot_axis((0, 0, 1), -120.0)
    t = np.array([sx_, sy_, R.GEAR_Z[0] + 4.5]) - Rz @ np.array([-10.0, 0.0, 17.1])
    place(sv, M(Rz, t), "turret_servo", st, (0, 0, -60), sku="2000-0025-0003")
    g = vendor_proto("v_2305", "2305-0025-0048")
    place(g, M(t=(sx_, sy_, R.GEAR_Z[0] + 1.2)), "turret_pinion", st, (0, 0, 50), sku="2305-0025-0048")


def build_turret_base():
    st = 15
    z0, z1 = R.GEAR_Z
    ty = R.TURRET_Y
    base = gear_ring(z0, 8.0).union(cq.Workplane("XY").center(0, ty).circle(74.0).extrude(z1 - z0 - 8.0)
                                    .translate((0, 0, z0 + 8.0)))
    base = base.cut(cq.Workplane("XY").center(0, ty).circle(46.0).extrude(30).translate((0, 0, z0 - 5)))
    for sx in (-1, 1):                     # отверстия под уголки щёк (шаг 16)
        for yy in (ty - 5.0, ty + 11.0):
            base = base.cut(cq.Workplane("XY").center(sx * (R.CHEEK_IN + 2.5 + 8.0), yy).circle(2.1).extrude(30)
                            .translate((0, 0, z0 - 5)))
    # 3 лапки под внутреннее кольцо подшипника: сзади, справа, слева (при ±30° не заходят на ролик R1)
    tab = cq.Workplane("XY").circle(64.5).circle(56.0).extrude(4).translate((0, 0, R.DECK_Z[0] + 2)) \
        .intersect(cq.Workplane("XY").box(30, 200, 50).translate((0, -100, R.DECK_Z[0] + 10))) \
        .union(cq.Workplane("XY").box(12, 8, z0 - R.DECK_Z[0] - 2, centered=False).translate((-6, -61.5, R.DECK_Z[0] + 2)))
    tab = tab.cut(cq.Workplane("XY").center(0, -57.5).circle(2.1).extrude(60).translate((0, 0, R.DECK_Z[0] - 5)))
    tp = cq_proto("turret_clamp", tab, M_PRINT, "PRINT-TURRET-CLAMP", "Лапка подшипника (печать)")
    for k, ang in enumerate((-90.0, 0.0, 180.0)):            # мировые направления при нуле: назад, вправо, влево
        a = math.radians(ang)
        x, y = 57.5 * math.cos(a), ty + 57.5 * math.sin(a)
        base = base.cut(cq.Workplane("XY").center(x, y).circle(2.1).extrude(60).translate((0, 0, R.DECK_Z[0] - 5)))
        place(tp, M(rot_axis((0, 0, 1), ang + 90.0), (0, ty, 0)), f"turret_clamp_{k}", st, (0, 0, -50), group="clamp")
        screw("2800-0004-0030", (x, y, z1), (0, 0, -1), f"scr_tb_{k}", st, (0, 0, 50))
    bp = cq_proto("turret_base", base, M_GEAR, "PRINT-TURRET-GEAR", "Поворотное основание с венцом 190 зуб. (печать)")
    place(bp, np.eye(4), "turret_base", st, (0, 0, 70))


def cheek_trsf(side):
    if side == "R":
        Rm = np.array([[0, -1, 0], [0, 0, -1], [1, 0, 0]], float)
        return M(Rm, (R.CHEEK_IN + 2.5, R.TURRET_Y + 77.0, 185.0))
    Rm = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)
    return M(Rm, (-R.CHEEK_IN - 2.5, R.TURRET_Y - 147.0, 185.0))


def cheek_holes(side):
    """отверстия Ø14 в координатах производителя пластины 1116-0088-0232 (X — высота, Z — длина)"""
    xv = R.FW_Z - 185.0
    if side == "R":
        return [("FW", xv, 77.0 + R.FW_U), ("FWM", xv, 77.0 + R.FWM_U), ("GATE", 16.0, 40.0)]
    return [("FW", xv, 224.0 - 77.0 - R.FW_U)]


def build_turret_shooter():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    st = 16
    yw, zw = R.TURRET_Y - R.FW_U, R.FW_Z
    for side, sx in (("L", -1), ("R", 1)):
        shape, meta = vendor.load("1116-0088-0232")
        s = list(geom.solids(shape))[0]
        cut = None
        for nm, xv, zv in cheek_holes(side):
            c = cq.Workplane("XZ").center(xv, zv).circle(7.0).extrude(-4).translate((0, -0.5, 0))
            cut = c if cut is None else cut.union(c)
        s2 = BRepAlgoAPI_Cut(s, cut.val().wrapped).Shape()
        p = Proto(f"cheek_{side}", compound([s2]), [(s2, M_ALU)], "1116-0088-0232", "Щека турели 1116-0088-0232")
        PROTOS[p.key] = p
        place(p, cheek_trsf(side), f"turret_cheek_{side}", st, (sx * 70, 0, 40), group="cheek")
        # уголок щека -> основание (печать), снаружи щеки
        xo = R.CHEEK_IN + 2.5
        b = cq.Workplane("XY").box(4, 30, 20, centered=False).translate((xo, R.TURRET_Y - 15, R.GEAR_Z[1])) \
            .union(cq.Workplane("XY").box(12, 30, 4, centered=False).translate((xo, R.TURRET_Y - 15, R.GEAR_Z[1])))
        for yy in (R.TURRET_Y - 5, R.TURRET_Y + 11):
            b = b.cut(cq.Workplane("YZ").center(yy, 193.0).circle(2.1).extrude(10).translate((xo - 2, 0, 0)))
            b = b.cut(cq.Workplane("XY").center(xo + 8, yy).circle(2.1).extrude(10).translate((0, 0, R.GEAR_Z[1] - 2)))
        if sx < 0:
            b = b.mirror("YZ")
        bp = cq_proto(f"cheek_bracket_{side}", b, M_PRINT, "PRINT-CHEEK-BRACKET", "Уголок щеки (печать)")
        place(bp, np.eye(4), f"cheek_bracket_{side}", st, (sx * 50, 0, 30), group="cheek_bracket")
        bb = vendor_proto("v_1611", "1611-0514-4008")
        x0 = (xo - 4.0) if sx > 0 else -(xo - 4.0)
        place(bb, axis_place("1611-0514-4008", x0, yw, zw, flip=sx < 0), f"turret_bearing_FW_{side}", st,
              (sx * 50, 0, 0), sku="1611-0514-4008", group="bearing")
    sh = vendor_proto("v_shaft144", "2106-4008-1440")
    place(sh, axis_place("2106-4008-1440", -(R.CHEEK_IN + 2.5 + 1.2) - 4.3, yw, zw), "shaft_FW", st, (-200, 0, 0),
          sku="2106-4008-1440")
    for i, xc in enumerate((-16.0, 16.0)):
        hs = 1 if xc > 0 else -1
        wheel_on_hub("3613-0014-0096", "1309-0016-4008", xc, yw, zw, hs, f"gecko96_{i}", st, (0, 0, 80),
                     mat_fn=gecko_mat(True))


def build_turret_motor():
    st = 17
    yw, ym, z = R.TURRET_Y - R.FW_U, R.TURRET_Y - R.FWM_U, R.FW_Z
    xin, xo = R.CHEEK_IN, R.CHEEK_IN + 2.5
    p = vendor_proto("v_5203-2402-0001", "5203-2402-0001", mat_fn=motor_mat)
    place(p, M(t=(xin, ym, z)) @ canon("5203-2402-0001"), "motor_flywheel", st, (-130, 0, 0), sku="5203-2402-0001")
    for k, (dy, dz) in enumerate(((8, 8), (8, -8), (-8, 8), (-8, -8))):
        screw("2800-0004-0008", (xo, ym + dy, z + dz), (-1, 0, 0), f"scr_fwm_{k}", st, (45, 0, 0))
    pl = vendor_proto("v_pulley", "3422-4008-0020")
    for nm, y in (("pulley_motor_FW", ym), ("pulley_FW", yw)):
        place(pl, axis_place("3422-4008-0020", xo + 2.0, y, z), nm, st, (50, 0, 0), sku="3422-4008-0020",
              group=f"pulley_{st}")
    xb = xo + 2.0 + BELT_DX - 3.0
    shp = R.belt_x((ym, z), R.GT2_20T_PD / 2, (yw, z), R.GT2_20T_PD / 2, xb)
    bp = cq_proto("belt_flywheel", shp, M_BELT, "3423-0006-0312", "Ремень GT2 312 мм")
    place(bp, np.eye(4), "belt_flywheel", st, (90, 0, 0), sku="3423-0006-0312", group=f"belt_{st}")


def gate_pivot():
    """ось сервы шлюза: отверстие правой щеки (Z производителя 40, X 16)"""
    return (R.TURRET_Y + 77.0 - 40.0, 185.0 + 16.0)


def build_turret_hood_gate():
    st = 18
    yw, zw = R.TURRET_Y - R.FW_U, R.FW_Z
    # капот: кусок широкого листа 1117-0216-0352, изогнут по R109 вокруг оси флайвила (впереди-сверху мяча)
    hood = R.arc_band(yw, zw, 109.0, 109.0 + R.POLY_T, -25.0, 30.0, -45.0, 45.0)
    py, pz = gate_pivot()
    win = cq.Workplane("XY").box(34, 30, 30, centered=False).translate((13, yw + 100, zw - 40))
    hood = hood.cut(win)
    hp = cq_proto("hood", hood, M_POLY, "1117-0216-0352", "Капот (кусок широкого листа, изогнут R109)")
    place(hp, np.eye(4), "hood", st, (0, 60, 40))
    for side, sx, a0 in (("L", -1, -25.0), ("R", 1, 8.0)):
        x0, x1 = (45.0, R.CHEEK_IN) if sx > 0 else (-R.CHEEK_IN, -45.0)
        rib = R.arc_band(yw, zw, 109.0 + R.POLY_T, 116.0, a0, 30.0, x0, x1)
        pr = cq_proto(f"hood_rib_{side}", rib, M_PRINT, "PRINT-HOOD-RIB", "Ребро капота (печать)")
        place(pr, np.eye(4), f"hood_rib_{side}", st, (sx * 40, 30, 0), group="hood_rib")
    # шлюз: серва снаружи правой щеки, вал внутрь (−X), лопатка над мячом №1
    xo = R.CHEEK_IN + 2.5
    sv = vendor_proto("v_servo", "2000-0025-0003")
    Rg = np.array([[0, 0, -1], [1, 0, 0], [0, -1, 0]], float)
    t = np.array([xo, py, pz]) - Rg @ np.array([-10.0, 0.0, 12.0])
    place(sv, M(Rg, t), "gate_servo", st, (70, 0, 0), sku="2000-0025-0003")
    hub = vendor_proto("v_servohub", "1906-0025-0032")
    place(hub, axis_place("1906-0025-0032", xo - 5.1, py, pz, flip=True), "gate_servohub", st, (50, 0, 0),
          sku="1906-0025-0032")
    b1 = ball_pos(1)
    tip = np.array([b1[1] + 4.0, b1[2] + R.BALL_R + 4.0])
    d = tip - np.array([py, pz])
    Lp = float(np.linalg.norm(d))
    ang = math.degrees(math.atan2(d[1], d[0]))
    paddle = cq.Workplane("XY").box(xo - 5.1 - 4.6 - 15.0, Lp + 8, 6).translate(((xo - 9.7 + 15.0) / 2, Lp / 2 - 4, 0)) \
        .union(cq.Workplane("YZ").circle(16.0).extrude(4).translate((xo - 9.7 - 4, 0, 0)))
    paddle = paddle.rotate((0, 0, 0), (1, 0, 0), ang - 90.0).translate((0, py, pz))
    fp = cq_proto("gate_finger", paddle, M_PRINT, "PRINT-GATE-FINGER", "Лопатка шлюза (печать)")
    place(fp, np.eye(4), "gate_finger", st, (40, 30, 30))


def honeycomb_roof():
    z0, z1 = R.ROOF_Z
    u0, u1 = 59.0, 151.0
    w = R.CHEEK_IN + 2.5 + 2.5
    y0, y1 = R.TURRET_Y - u1, R.TURRET_Y - u0
    top = cq.Workplane("XY").box(2 * w, y1 - y0, z1 - z0, centered=False).translate((-w, y0, z0))
    for sx in (-1, 1):
        x0 = (R.CHEEK_IN + 2.5) if sx > 0 else -w
        top = top.union(cq.Workplane("XY").box(2.5, y1 - y0, z0 - 250.0, centered=False).translate((x0, y0, 250.0)))
        for uu in (67.0, 99.0, 131.0):
            for zz in (257.0, 265.0):
                top = top.cut(cq.Workplane("YZ").center(R.TURRET_Y - uu, zz).circle(2.1).extrude(10)
                              .translate((sx * (R.CHEEK_IN + 1), 0, 0)))
    hexes = None
    r, dx = 6.0, 6.0 * math.sqrt(3) + 1.6
    rows = int((y1 - y0 - 10) / (1.5 * r + 1.4))
    for j in range(rows):
        yy = y0 + 8 + j * (1.5 * r + 1.4)
        off = (dx / 2) if j % 2 else 0.0
        xx = -w + 8 + off
        while xx < w - 8:
            h = cq.Workplane("XY").polygon(6, 2 * r).extrude(1.2).translate((xx, yy, z1 - 1.2))
            hexes = h if hexes is None else hexes.union(h)
            xx += dx
    return top.cut(hexes) if hexes is not None else top


def build_turret_roof_camera():
    st = 19
    rp = cq_proto("roof", honeycomb_roof(), M_ROOF, "PRINT-ROOF", "Крыша-соты (печать)")
    place(rp, np.eye(4), "turret_roof", st, (0, 0, 90))
    for sx in (-1, 1):
        for uu in (67.0, 99.0, 131.0):
            for zz in (257.0, 265.0):
                screw("2800-0004-0008", (sx * (R.CHEEK_IN + 2.5 + 2.5), R.TURRET_Y - uu, zz), (-sx, 0, 0),
                      f"scr_roof_{sx}_{int(uu)}_{int(zz)}", st, (sx * 40, 0, 60))
    # Limelight 3A на турели: смотрит назад (по выстрелу) и вверх на 20°
    ll = vendor_proto("v_ll", "3122-0002-0001")
    c, s = math.cos(math.radians(20)), math.sin(math.radians(20))
    Rll = np.column_stack([(-1, 0, 0), (0, -c, s), (0, s, c)])
    ly = R.TURRET_Y - 148.0
    t = np.array([0.0, ly, 246.0]) - Rll @ np.array([79.5, 8.8, 16.2])
    place(ll, M(Rll, t), "limelight", st, (0, -60, 30), sku="3122-0002-0001")
    shelf = cq.Workplane("XY").box(2 * R.CHEEK_IN, 26, 4, centered=False).translate((-R.CHEEK_IN, ly - 2, 222.0))
    for sx in (-1, 1):
        x0 = (R.CHEEK_IN - 4) if sx > 0 else -R.CHEEK_IN
        tab = cq.Workplane("XY").box(4, 26, 30, centered=False).translate((x0, ly - 2, 222.0))
        for zz in (233.0, 241.0):
            tab = tab.cut(cq.Workplane("YZ").center(ly + 11, zz).circle(2.1).extrude(10).translate((x0 - 2, 0, 0)))
        shelf = shelf.union(tab)
    mp = cq_proto("ll_mount", shelf, M_PRINT, "PRINT-LL-MOUNT", "Кронштейн Limelight на турели (печать)")
    place(mp, np.eye(4), "ll_mount", st, (0, -40, -20))


def build_turret():
    build_turret_deck()
    build_turret_base()
    build_turret_shooter()
    build_turret_motor()
    build_turret_hood_gate()
    build_turret_roof_camera()


def place_centered(proto, Rm, center, name, step, explode, sku):
    xs = geom.bbox(proto.shape)
    c0 = np.array([(xs[0] + xs[3]) / 2, (xs[1] + xs[4]) / 2, (xs[2] + xs[5]) / 2])
    place(proto, M(Rm, np.array(center) - Rm @ c0), name, step, explode, sku=sku)


def build_electronics():
    xL, xR = -XO, XO
    ch = vendor_proto("v_ch", "REV-31-1595", mat_fn=rev_mat)
    Rm = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)
    place(ch, M(Rm, (xR + 6, -138.5, 160.0)), "control_hub", 21, (90, 0, 0), sku="REV-31-1595")
    eh = vendor_proto("v_eh", "REV-31-1153", mat_fn=rev_mat)
    Rl = np.array([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], float)
    place(eh, M(Rl, (xL - 6, -138.5, 209.5)), "expansion_hub", 21, (-90, 0, 0), sku="REV-31-1153")
    bm = vendor_proto("v_battmount", "1209-0001-0001")
    Rb = np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)
    place(bm, M(Rb, (xL, -100.0, 130.0)), "battery_mount", 20, (-60, 0, 0), sku="1209-0001-0001")
    bt = vendor_proto("v_battery", "3100-0012-0020", color_override=M_BATT)
    Rbt = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)
    t = np.array([xL - 8.0, -100.0, 130.0]) - Rbt @ np.array([11.8, 1.45, 0.0])
    place(bt, M(Rbt, t), "battery", 20, (-120, 0, 0), sku="3100-0012-0020")
    # выключатель Floodgate — снаружи ПРАВОЙ пластины сзади вверху (над Control Hub), клавиша наружу
    sw = vendor_proto("v_switch", "3103-0005-0001")
    Rs = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)
    place_centered(sw, Rs, (xR + 14.0, -183.0, 262.0), "power_switch", 20, (60, 0, 0), "3103-0005-0001")
    # датчик цвета — снаружи левой стенки колена, видит мяч №2 через окно
    cs = vendor_proto("v_cs", "REV-31-1557")
    Rc = np.column_stack([(0, 1, 0), (-1, 0, 0), (0, 0, 1)])
    b2 = ball_pos(2)
    place_centered(cs, Rc, (-R.LANE_HALF - 3 - 8.6, b2[1], b2[2]), "color_sensor", 21, (-60, 0, 0), "REV-31-1557")


SIGN_L, SIGN_H, SIGN_T = 230.0, 66.0, 3.0      # табличка: R402 ≥ 165,1 × 63,5 мм
SIGN_DIGIT_H = 48.0                            # R403: 57 ± 12,7 мм (2,25″ ± 0,5″)
SIGN_Y = (-40.0, 176.0)                        # стойки в отверстиях сетки: столбцы 22 и 49
SIGN_Z = 248.0                                 # ряд 22 (v3: пластины ниже)


def sign_digits(font):
    """Цифры номера высотой SIGN_DIGIT_H (по факту, а не по кеглю шрифта)."""
    probe = cq.Workplane("YZ").text(R.TEAM_NUMBER, 50, 1.0, fontPath=font, halign="center", valign="center")
    h = probe.val().BoundingBox().zlen
    return cq.Workplane("YZ").text(R.TEAM_NUMBER, 50 * SIGN_DIGIT_H / h, 1.0, fontPath=font, halign="center",
                                   valign="center")


def build_signs_balls():
    xL, xR = -XO, XO
    font = R.FONT
    ya, yb = SIGN_Y
    yc = (ya + yb) / 2
    y0 = ya - (SIGN_L - (yb - ya)) / 2
    for side, sx in (("L", -1), ("R", 1)):
        x0 = xR + 24.6 if sx > 0 else xL - 27.6
        plate = cq.Workplane("XY").box(SIGN_T, SIGN_L, SIGN_H, centered=False).translate((x0, y0, SIGN_Z - SIGN_H / 2))
        for yy in SIGN_Y:
            plate = plate.cut(cq.Workplane("YZ").center(yy, SIGN_Z).circle(2.15).extrude(20, both=True)
                              .translate((x0 + SIGN_T / 2, 0, 0)))
        pp = cq_proto(f"sign_{side}", plate, M_RED, "PRINT-SIGN", "Табличка номера (печать)")
        place(pp, np.eye(4), f"sign_{side}", 23, (sx * 50, 0, 0))
        try:
            txt = sign_digits(font)
            if sx < 0:
                txt = txt.rotate((0, 0, 0), (0, 0, 1), 180)
            txt = txt.translate(((x0 + SIGN_T) if sx > 0 else x0, yc, SIGN_Z))
            tp = cq_proto(f"sign_{side}_num", txt, M_WHITE, None, "Цифры номера")
            place(tp, np.eye(4), f"sign_{side}_number", 23, (sx * 50, 0, 0), sku="PRINT-SIGN", label=False)
        except Exception as e:
            print("text skipped", e)
        so = vendor_proto("v_1501", "1501-0006-0240")
        for k, yy in enumerate(SIGN_Y):
            xs = (xR + 12.3) if sx > 0 else (xL - 12.3)
            place(so, axis_place("1501-0006-0240", xs, yy, SIGN_Z), f"sign_{side}_standoff{k}", 23, (sx * 30, 0, 0),
                  sku="1501-0006-0240")
    ball = cq.Workplane("XY").sphere(R.BALL_R)
    for k in range(5):
        ball = ball.cut(cq.Workplane("XY").circle(7).extrude(80, both=True).rotate((0, 0, 0), (1, 0, 0), 36 * k)
                        .rotate((0, 0, 0), (0, 0, 1), 72 * k))
    bp = cq_proto("pollen", ball, M_POLLEN, "POLLEN", "POLLEN")
    for k in range(1, 5):
        place(bp, M(t=ball_pos(k)), f"pollen_{k}", 23, (0, 40 + 30 * k, 120), sku="POLLEN", label=k == 1)


def build_kit_only():
    """детали из списка покупок, которых нет на роботе (только для миниатюр) — шаг 99"""
    dh = vendor_proto("v_dh", "REV-31-1596")
    place(dh, M(t=(0, 0, -2000)), "driver_hub", 99, sku="REV-31-1596", label=False)


def build_all():
    build_chassis()
    build_plates()
    build_brackets_and_standoffs()
    build_ramp()
    build_chute()
    build_conveyor()
    build_intake()
    build_conveyor_motor()
    build_turret()
    build_electronics()
    build_signs_balls()
    build_kit_only()


# =========================================================================== экспорт GLB
def tess_params(p, diag):
    sku = p.sku or ""
    if sku.startswith(("2800-", "2812-", "2801-")):
        return 0.12, 0.9
    if sku in ("2923-1024-4008",):
        return 0.15, 0.7
    if sku.startswith(("3613-", "3632-")) or p.key.startswith("strafer_wheel"):
        return 0.4, 0.55
    if sku.startswith(("1116-", "1117-")) or p.key.startswith(("plate_", "ramp_", "lane_", "funnel_")):
        return 0.3, 0.6
    return max(0.08, diag * 0.003), 0.45


def tess_proto(p):
    """-> {material: (V, N, F)} в координатах прототипа"""
    xs = geom.bbox(p.shape)
    diag = math.dist(xs[:3], xs[3:])
    lin, ang = tess_params(p, diag)
    out = defaultdict(lambda: ([], [], [], 0))
    acc = {}
    for s, mt in p.parts:
        for V, Nn, F, fi in geom.tessellate(s, lin, ang):
            if mt not in acc:
                acc[mt] = [[], [], [], 0]
            a = acc[mt]
            a[0].append(V.astype(np.float32))
            a[1].append(Nn.astype(np.float32))
            a[2].append((F + a[3]).astype(np.uint32))
            a[3] += len(V)
    res = {}
    for mt, (Vs, Ns, Fs, n) in acc.items():
        if not Vs:
            continue
        res[mt] = (np.concatenate(Vs), np.concatenate(Ns), np.concatenate(Fs))
    return res


def write_glb(path, insts):
    meshes = {}
    for key in {i["proto"] for i in insts}:
        meshes[key] = tess_proto(PROTOS[key])
    mats = list(MATS.keys())
    bin_chunks = []
    offset = 0
    bviews, accs, gl_meshes = [], [], []
    mesh_index = {}

    def add_view(arr, target):
        nonlocal offset
        b = arr.tobytes()
        pad = (-len(b)) % 4
        bin_chunks.append(b + b"\0" * pad)
        bviews.append(dict(buffer=0, byteOffset=offset, byteLength=len(b), target=target))
        offset += len(b) + pad
        return len(bviews) - 1

    tri_total = 0
    for key, prims in meshes.items():
        gprims = []
        for mt, (V, Nn, F) in prims.items():
            nl = np.linalg.norm(Nn, axis=1, keepdims=True)
            Nn = Nn / np.maximum(nl, 1e-9)
            vi = add_view(V, 34962)
            accs.append(dict(bufferView=vi, componentType=5126, count=len(V), type="VEC3",
                             min=V.min(0).tolist(), max=V.max(0).tolist()))
            pa = len(accs) - 1
            ni = add_view(Nn.astype(np.float32), 34962)
            accs.append(dict(bufferView=ni, componentType=5126, count=len(Nn), type="VEC3"))
            na = len(accs) - 1
            ii = add_view(F.reshape(-1).astype(np.uint32), 34963)
            accs.append(dict(bufferView=ii, componentType=5125, count=int(F.size), type="SCALAR"))
            ia = len(accs) - 1
            gprims.append(dict(attributes=dict(POSITION=pa, NORMAL=na), indices=ia, material=mats.index(mt)))
            tri_total += len(F)
        mesh_index[key] = len(gl_meshes)
        gl_meshes.append(dict(name=key, primitives=gprims))
    nodes = [dict(name="SHMEL", matrix=[1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1], children=[])]
    for it in insts:
        nm = f"S{it['step']:02d}|{it['name']}|{it['sku'] or ''}"
        m = it["M"]
        nodes.append(dict(name=nm, mesh=mesh_index[it["proto"]], matrix=m.T.reshape(-1).tolist()))
        nodes[0]["children"].append(len(nodes) - 1)
    gmats = []
    for mt in mats:
        d = MATS[mt]
        g = dict(name=mt, pbrMetallicRoughness=dict(baseColorFactor=d["rgba"], metallicFactor=d["metal"],
                                                     roughnessFactor=d["rough"]), doubleSided=True)
        if d["rgba"][3] < 0.99:
            g["alphaMode"] = "BLEND"
        gmats.append(g)
    gltf = dict(asset=dict(version="2.0", generator="SHMEL assembly.py"), scene=0, scenes=[dict(nodes=[0])],
                nodes=nodes, meshes=gl_meshes, materials=gmats, accessors=accs, bufferViews=bviews,
                buffers=[dict(byteLength=offset)])
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    binb = b"".join(bin_chunks)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A))
        f.write(js)
        f.write(struct.pack("<II", len(binb), 0x004E4942))
        f.write(binb)
    return tri_total


# =========================================================================== экспорт STEP
def write_step(path, insts):
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorSurf
    from OCP.TDataStd import TDataStd_Name
    from OCP.Quantity import Quantity_ColorRGBA, Quantity_Color, Quantity_TOC_RGB
    from OCP.TopLoc import TopLoc_Location
    from OCP.Interface import Interface_Static
    doc = TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    plabel = {}
    for key in {i["proto"] for i in insts}:
        p = PROTOS[key]
        lab = st.AddShape(p.shape, False)
        TDataStd_Name.Set_s(lab, TCollection_ExtendedString(p.title or key))
        for s, mt in p.parts:
            sub = st.AddSubShape(lab, s)
            if sub.IsNull():
                continue
            r, g, b, a = MATS[mt]["rgba"]
            ct.SetColor(sub, Quantity_ColorRGBA(Quantity_Color(r, g, b, Quantity_TOC_RGB), a), XCAFDoc_ColorSurf)
        plabel[key] = lab
    root = st.NewShape()
    TDataStd_Name.Set_s(root, TCollection_ExtendedString("SHMEL FTC BIOBUZZ 2026-27"))
    for it in insts:
        comp = st.AddComponent(root, plabel[it["proto"]], TopLoc_Location(geom.from_mat4(it["M"])))
        TDataStd_Name.Set_s(comp, TCollection_ExtendedString(f"S{it['step']:02d} {it['name']} {it['sku'] or ''}"))
    st.UpdateAssemblies()
    from OCP.STEPControl import STEPControl_Controller
    STEPControl_Controller.Init_s()          # иначе параметры write.* ещё не заведены и молча не применяются
    Interface_Static.SetCVal_s("write.step.schema", "AP214")
    Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)   # без p-кривых: файл заметно легче, CAD их пересчитает
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.SetNameMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    w.Write(path)


# =========================================================================== отчёты
def inst_bbox(it):
    x = geom.bbox(PROTOS[it["proto"]].shape)
    corners = np.array([[a, b, c, 1] for a in (x[0], x[3]) for b in (x[1], x[4]) for c in (x[2], x[5])])
    w = (it["M"] @ corners.T).T[:, :3]
    return w.min(0), w.max(0)


# исходные номера -> итоговые 22 шага (5 — сверловка, 21 — проводка: без новых деталей)
REMAP = {}   # v3: шаги проставлены сразу финальными номерами (1–23)


def main():
    build_all()
    for it in INST:
        it["step"] = REMAP.get(it["step"], it["step"])
    os.makedirs(OUT, exist_ok=True)
    lo = np.array([1e9] * 3)
    hi = -lo
    for it in INST:
        if it["sku"] == "POLLEN" or it["step"] >= 99:
            continue
        a, b = inst_bbox(it)
        lo = np.minimum(lo, a)
        hi = np.maximum(hi, b)
    env = dict(width=float(hi[0] - lo[0]), length=float(hi[1] - lo[1]), height=float(hi[2] - min(0, lo[2])),
               min=[round(v, 2) for v in lo], max=[round(v, 2) for v in hi])
    print("envelope (по реальной геометрии):", {k: (round(v, 1) if isinstance(v, float) else v) for k, v in env.items()})
    # v3: поворот турели — поворотные детали (шаги 15–19) не должны задевать боковые пластины ниже их верха
    rot = [it for it in INST if 15 <= it["step"] <= 19]
    x_max, worst = 0.0, None
    for phi in range(-int(R.TURRET_RANGE), int(R.TURRET_RANGE) + 1, 5):
        c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
        for it in rot:
            a, b = inst_bbox(it)
            if a[2] > R.PLATE_TOP:
                continue
            for cx in (a[0], b[0]):
                for cyy in (a[1], b[1]):
                    dy = cyy - R.TURRET_Y
                    xr = cx * c - dy * s
                    if abs(xr) > x_max:
                        x_max, worst = abs(xr), (it["name"], phi)
    env["turret"] = dict(range_deg=R.TURRET_RANGE, x_max=round(x_max, 1), clearance=round(R.PL_X - x_max, 1),
                         worst=worst, axis_y=round(R.TURRET_Y, 1),
                         balls=[[round(v, 1) for v in ball_pos(k)] for k in range(1, 5)])
    print("турель ±%d°: max |X| = %.1f (до пластины %.1f мм), %s" % (R.TURRET_RANGE, x_max, R.PL_X - x_max, worst))
    tris = write_glb(os.path.join(OUT, "shmel_detail.glb"), INST)
    print("GLB треугольников:", tris, "экземпляров:", len(INST), "прототипов:", len({i['proto'] for i in INST}))
    # метаданные для инструкции
    rows = []
    for it in INST:
        a, b = inst_bbox(it)
        rows.append(dict(name=it["name"], step=it["step"], sku=it["sku"], proto=it["proto"], explode=it["explode"],
                         group=it["group"], label=it["label"], center=[round(v, 2) for v in ((a + b) / 2)],
                         bmin=[round(v, 2) for v in a], bmax=[round(v, 2) for v in b]))
    titles = {k: p.title for k, p in PROTOS.items()}
    json.dump(dict(instances=rows, titles=titles, envelope=env), open(os.path.join(OUT, "instructions.json"), "w"),
              ensure_ascii=False, indent=0)
    if "--no-step" not in sys.argv:
        write_step(os.path.join(OUT, "shmel_detail.step"), [i for i in INST if i["step"] < 99])   # без «только для набора»
        print("STEP:", round(os.path.getsize(os.path.join(OUT, "shmel_detail.step")) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
