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
    elif sku == "2106-4008-3120":     # X 0..312.7, E-клипса у X≈4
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
        s2 = BRepAlgoAPI_Cut(s, cut.val().wrapped).Shape()
        p = Proto(f"plate_{side}", compound([s2]), [(s2, M_ALU)], "1116-0232-0424",
                  "Пластина 1116-0232-0424 (рассверлена)")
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
            place(p, np.eye(4), f"bracket_{side}_{bn}", 8, (sx * 50, 0, 30), group="bracket")
            for (yy, zz) in ph:   # винт изнутри робота сквозь пластину и уголок, гайка снаружи
                screw("2800-0004-0010", (sx * R.PL_X, yy, zz), (sx, 0, 0), f"scr_br_{side}_{bn}_{int(yy)}_{int(zz)}", 8,
                      (-sx * 40, 0, 0))
                nut((sx * (XO + 5), yy, zz), (sx, 0, 0), f"nut_br_{side}_{bn}_{int(yy)}_{int(zz)}", 8, (sx * 40, 0, 0))
            for yy in rh:         # винт сверху в полку рамы, гайка внутри рамы (снизу)
                screw("2800-0004-0010", (sx * 148, yy, R.RAIL_Z1 + 4), (0, 0, -1), f"scr_rail_{side}_{bn}_{int(yy)}", 8,
                      (0, 0, 40))
                nut((sx * 148, yy, R.RAIL_Z1 - 2.5), (0, 0, -1), f"nut_rail_{side}_{bn}_{int(yy)}", 8, (0, 0, -30))
    # стяжки REX 264 (шаг 9) и их винты
    sp = vendor_proto("v_1516", "1516-4008-2640")
    for nm, p, st in (("sup1", R.SUP1, 9), ("sup2", R.SUP2, 9), ("top_front", R.TOP_F, 9), ("top_rear", R.TOP_R, 9),
                      ("hood1", R.HOOD_S1, 11), ("hood2", R.HOOD_S2, 11), ("servo", R.SERVO_S, 19)):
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
    RM = ramp_M()
    # 1) широкая рампа: 216 x 124, губа (край листа) на s = S_LIP
    wide = poly_piece("ramp_wide", "1117-0216-0352", -4, 212, -4, 120, title="Широкая рампа 216×124")
    Mv = np.eye(4)
    Mv[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    Mv[:3, 3] = (-104.0, R.S_LIP - 4.0 + 0.0, -3.0)
    Mv[1, 3] = R.S_LIP - 4.0
    # vendor z=-4 -> s=S_LIP ; s = (S_LIP-4) - z
    place(wide, RM @ Mv, "ramp_wide", 10, (0, 0, 120), group="ramp_wide")
    # 2) держатели губы (печать) + винты
    for side, sx in (("L", -1), ("R", 1)):
        p = cq_proto(f"lip_hanger_{side}", lip_hanger(side), M_PRINT, "PRINT-LIP-HANGER", "Держатель губы (печать)")
        place(p, np.eye(4), f"lip_hanger_{side}", 10, (sx * 60, 0, 0), group="lip_hanger")
        ya = 144.0
        for zz in (44.0, 60.0):
            screw("2800-0004-0010", (sx * (R.RAIL_X_IN - 6), ya, zz), (sx, 0, 0), f"scr_lh_{side}_{int(zz)}", 10,
                  (-sx * 40, 0, 0))
    # 3) стенки воронки — куски полосы 40 мм длиной 130, повернуты в плоскости рампы
    for side, sx in (("L", -1), ("R", 1)):
        p0 = np.array([sx * (R.LANE_HALF + 0.75), R.S_NARROW_END + 2])
        p1 = np.array([sx * (R.WIDE_HALF - 0.75), R.S_LIP - 3])
        L = float(np.linalg.norm(p1 - p0))
        piece = poly_piece(f"funnel_wall_{side}", "1117-0040-0352", -4, 36, -4, -4 + L,
                           title=f"Стенка воронки {L:.0f} мм")
        # vendor: X -> w (0..40), Y(толщина) -> поперёк, Z -> вдоль стенки
        Mw = np.eye(4)
        Mw[:3, :3] = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]
        Mw[:3, 3] = (-0.75, 4.0, 4.0 - 1.5)
        ang = math.degrees(math.atan2(p1[0] - p0[0], p1[1] - p0[1]))
        Rw = M(rot_axis((0, 0, 1), -ang))
        place(piece, RM @ M(t=(p0[0], p0[1], 0)) @ Rw @ Mw, f"funnel_wall_{side}", 10, (sx * 50, 0, 60),
              group="funnel_wall")
    # 4) узкая рампа (плоская часть 200 мм) + капот (изгиб R109) — одна полоса 88×264
    _, _, s_fing, _ = R.gate_geometry()
    slot = cq.Workplane("XY").box(9, 10, 18, centered=False).translate((40 - 1 + 2.7 - 4.5 + 1, -5, 196 - (s_fing + 4)))
    narrow = poly_piece("ramp_narrow", "1117-0088-0352", -4, 84, -4, 196, extra_cut=slot,
                        title="Узкая рампа 88×264 (с капотом)")
    Mn = np.eye(4)
    Mn[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    Mn[:3, 3] = (-40.0, 196.0, -1.5)
    place(narrow, RM @ Mn, "ramp_narrow", 11, (0, 0, 120), group="ramp_narrow")
    a_foot = math.degrees(math.atan2(-R.N[1], -R.N[0]))
    a_exit = -90.0 - R.EXIT_DEG
    hood = R.arc_band(R.FW[0], R.FW[1], R.HOOD_R, R.HOOD_R + R.POLY_T, a_exit, a_foot, -R.LANE_HALF, R.LANE_HALF)
    hood = hood.cut(R.on_ramp(R.box(-1.5, 7.5, -14, 0.5, -6, 3)))
    hp = cq_proto("hood_arc", hood, M_POLY, "1117-0088-0352", "Капот (часть полосы, изогнута)")
    place(hp, np.eye(4), "hood_arc", 11, (0, -40, 90), group="ramp_narrow")
    # 5) стенки дорожки
    win = cq.Workplane("XY").box(12, 10, 20, centered=False).translate((10 - 4 + 4 - 6 + 12 - 12 + 4, -5, 196 - 172 - 10))
    for side, sx in (("L", -1), ("R", 1)):
        piece = poly_piece(f"lane_wall_{side}", "1117-0040-0352", -4, 36, -4, 188,
                           extra_cut=win if side == "L" else None, title="Стенка дорожки 192 мм")
        Mw = np.eye(4)
        if sx > 0:
            Mw[:3, :3] = [[0, -1, 0], [0, 0, -1], [1, 0, 0]]
            Mw[:3, 3] = (R.LANE_HALF + 1.5, 196.0, 4.0)
        else:
            Mw[:3, :3] = [[0, -1, 0], [0, 0, -1], [1, 0, 0]]
            Mw[:3, 3] = (-R.LANE_HALF, 196.0, 4.0)
        place(piece, RM @ Mw, f"lane_wall_{side}", 11, (sx * 60, 0, 40), group="lane_wall")
    # 6) рёбра капота (печать)
    for side, sx in (("L", -1), ("R", 1)):
        x0, x1 = (R.LANE_HALF + 1.5, R.LANE_HALF + 7.5) if sx > 0 else (-R.LANE_HALF - 7.5, -R.LANE_HALF - 1.5)
        rib = R.arc_band(R.FW[0], R.FW[1], R.HOOD_R + R.POLY_T, R.HOOD_R + 18, a_exit - 4, a_foot + 6, x0, x1)
        for p in (R.HOOD_S1, R.HOOD_S2):
            rib = rib.cut(cq.Workplane("YZ").center(p[0], p[1]).circle(4.2).extrude(x1 - x0 + 2).translate((x0 - 1, 0, 0)))
        pr = cq_proto(f"hood_rib_{side}", rib, M_PRINT, "PRINT-HOOD-RIB", "Ребро капота (печать)")
        place(pr, np.eye(4), f"hood_rib_{side}", 11, (sx * 50, 0, 50), group="hood_rib")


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
    g48 = vendor_proto("v_gecko48", "3613-4008-0048", mat_fn=gecko_mat(True))
    col = vendor_proto("v_collar", "2923-1024-4008")
    for nm, p, wheels in (("R1", R.R1, (-42, -14, 14, 42)), ("R2", R.R2, (-14, 14)), ("R3", R.R3, (-14, 14))):
        mode = "center" if nm in ("R1", "R2") else "clip_left"
        shaft(f"shaft_{nm}", p[0], p[1], 12, mode, -1)
        for i, xc in enumerate(wheels):
            place(g48, axis_place("3613-4008-0048", xc, p[0], p[1]), f"gecko48_{nm}_{i}", 12, (0, 0, 60),
                  sku="3613-4008-0048", group="gecko48")
        cx = [wheels[0] - 8 - 5.6] + [(a + b) / 2 for a, b in zip(wheels, wheels[1:])] + [wheels[-1] + 8 + 5.6]
        for j, c0 in enumerate(cx):
            place(col, axis_place("2923-1024-4008", c0, p[0], p[1]), f"collar_{nm}_{j}", 12, (0, 0, 45),
                  sku="2923-1024-4008", group="collar")
    # шкивы и ремни конвейера (шаг 13)
    pulley("pulley_R1_L", "L", R.R1[0], R.R1[1], 13, (-50, 0, 0))
    pulley("pulley_R2_L", "L", R.R2[0], R.R2[1], 13, (-50, 0, 0))
    pulley("pulley_R2_R", "R", R.R2[0], R.R2[1], 13, (50, 0, 0))
    pulley("pulley_R3_R", "R", R.R3[0], R.R3[1], 13, (50, 0, 0))
    belt("R1R2", "L", R.R1, R.R2, 13, "3423-0006-0184", (-90, 0, 0))
    belt("R2R3", "R", R.R2, R.R3, 13, "3423-0006-0184", (90, 0, 0))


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
    shaft("shaft_FR", R.FR[0], R.FR[1], 14, "clip_right", -1)
    for i, xc in enumerate((-100, -60, -20, 20, 60, 100)):
        hs = 1 if xc > 0 else -1
        wheel_on_hub("3632-0014-0072", "1309-0016-4008", xc, R.FR[0], R.FR[1], hs, f"gecko72_FR_{i}", 14, (0, 40, 40),
                     mat_fn=gecko_mat(False))
    motor("motor_intake", "5203-2402-0014", "L", R.M_FR[0], R.M_FR[1], 15, (110, 0, 0))
    pulley("pulley_motor_FR", "L", R.M_FR[0], R.M_FR[1], 15, (-50, 0, 0))
    pulley("pulley_FR_L", "L", R.FR[0], R.FR[1], 15, (-50, 0, 0))
    belt("intake", "L", R.M_FR, R.FR, 15, "3423-0006-0264", (-90, 0, 0))


def build_conveyor_motor():
    motor("motor_conveyor", "5203-2402-0014", "R", R.M_CV[0], R.M_CV[1], 16, (-110, 0, 0))
    pulley("pulley_motor_CV", "R", R.M_CV[0], R.M_CV[1], 16, (50, 0, 0))
    pulley("pulley_R1_R", "R", R.R1[0], R.R1[1], 16, (50, 0, 0))
    belt("conveyor", "R", R.M_CV, R.R1, 16, "3423-0006-0264", (90, 0, 0))


def build_flywheel():
    shaft("shaft_FW", R.FW[0], R.FW[1], 17, "clip_left", -1)
    for i, xc in enumerate((-16.0, 16.0)):
        hs = 1 if xc > 0 else -1        # ступицы снаружи, головки винтов в зазоре 8 мм между колёсами
        wheel_on_hub("3613-0014-0096", "1309-0016-4008", xc, R.FW[0], R.FW[1], hs, f"gecko96_{i}", 17, (0, 0, 70),
                     mat_fn=gecko_mat(True))
    for i, sx in enumerate((-1, 1)):
        xc = sx * 57.0
        wheel_on_hub("3628-0032-0082", "1313-1632-4008", xc, R.FW[0], R.FW[1], sx, f"flywheel_{i}", 17,
                     (sx * 60, 0, 60), spin=45.0, pattern="32", screw_sku="2800-0004-0012")
    motor("motor_flywheel", "5203-2402-0001", "R", R.M_FW[0], R.M_FW[1], 18, (-110, 0, 0))
    pulley("pulley_motor_FW", "R", R.M_FW[0], R.M_FW[1], 18, (50, 0, 0))
    pulley("pulley_FW_R", "R", R.FW[0], R.FW[1], 18, (50, 0, 0))
    belt("flywheel", "R", R.M_FW, R.FW, 18, "3423-0006-0232", (90, 0, 0))


def build_gate():
    f_reach, s_ball1, s_finger, pivot = R.gate_geometry()
    sv = vendor_proto("v_servo", "2000-0025-0003")
    Dy, Dz = R.D
    Ny, Nz = R.N
    Rm = np.array([[0, 0, 1], [Dy, Ny, 0], [Dz, Nz, 0]], float)
    t = np.array([-6.0, pivot[0], pivot[1]]) - Rm @ np.array([-10.0, 0.0, 17.1])
    place(sv, M(Rm, t), "gate_servo", 19, (-70, 0, -30), sku="2000-0025-0003")
    hub = vendor_proto("v_servohub", "1906-0025-0032")
    place(hub, axis_place("1906-0025-0032", -6.0 + 1.1, pivot[0], pivot[1]), "gate_servohub", 19, (-40, 0, -20),
          sku="1906-0025-0032")
    # палец (печать): от оси вдоль +N на 41.5 мм, толщина 6 по X
    fx0 = -6.0 + 1.1 + 4.6
    finger = cq.Workplane("XY").box(6, 16, 41.5 + 8, centered=False).translate((0, -8, -8))
    finger = finger.cut(cq.Workplane("YZ").circle(2.1).extrude(8).translate((-1, 0, 0)))
    finger = finger.edges("|X").fillet(2.5)
    Rf = np.array([[1, 0, 0], [0, Dy, Ny], [0, Dz, Nz]], float)
    fM = M(Rf, (fx0, pivot[0], pivot[1]))
    fp = cq_proto("gate_finger", finger, M_PRINT, "PRINT-GATE-FINGER", "Палец шлюза (печать)")
    place(fp, fM, "gate_finger", 19, (-30, 0, 40))
    # крепление сервы (печать)
    mount = servo_mount(pivot)
    mp = cq_proto("servo_mount", mount, M_PRINT, "PRINT-SERVO-MOUNT", "Крепление сервы (печать)")
    place(mp, np.eye(4), "servo_mount", 19, (-70, 0, -50))


def servo_mount(pivot):
    """плита под ушки сервы (X -29..-23) с окном под корпус + рычаг до стяжки SERVO_S"""
    Dy, Dz = R.D
    Ny, Nz = R.N

    def P(u, v):          # u — вдоль корпуса сервы (D), v — по нормали (N), от оси сервы
        return (pivot[0] + u * Dy + v * Ny, pivot[1] + u * Dz + v * Nz)
    # ушки сервы: X_v ±27.3 -> u в [-10-17.3, -10+37.3]
    outline = [P(-20, -14), P(46, -14), P(46, 10.5), P(-20, 10.5)]
    plate = cq.Workplane("YZ").polyline(outline).close().extrude(6).translate((-29.1, 0, 0))
    win = cq.Workplane("YZ").polyline([P(-11, -11), P(31, -11), P(31, 11), P(-11, 11)]).close().extrude(8).translate((-30, 0, 0))
    plate = plate.cut(win)
    sy, sz = R.SERVO_S
    a = P(-20, -14)
    arm = cq.Workplane("YZ").polyline([a, P(-4, -14), (sy + 9, sz + 2), (sy, sz - 9), (sy - 9, sz), (sy - 2, sz + 9)]).close() \
        .extrude(6).translate((-29.1, 0, 0))
    ring = cq.Workplane("YZ").center(sy, sz).circle(9).extrude(6).translate((-29.1, 0, 0))
    m = plate.union(arm).union(ring)
    m = m.cut(cq.Workplane("YZ").center(sy, sz).circle(4.2).extrude(10).translate((-31, 0, 0)))
    return m


def build_electronics():
    xL, xR = -XO, XO
    # Control Hub — снаружи правой пластины сзади (на стойках 6 мм)
    ch = vendor_proto("v_ch", "REV-31-1595", mat_fn=rev_mat)
    Rm = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)
    place(ch, M(Rm, (xR + 6, -138.5, 160.0)), "control_hub", 21, (90, 0, 0), sku="REV-31-1595")
    eh = vendor_proto("v_eh", "REV-31-1153", mat_fn=rev_mat)
    Rl = np.array([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], float)
    place(eh, M(Rl, (xL - 6, -138.5, 209.5)), "expansion_hub", 21, (-90, 0, 0), sku="REV-31-1153")
    # Аккумулятор в штатном креплении 1209-0001-0001 (снаружи левой пластины)
    bm = vendor_proto("v_battmount", "1209-0001-0001")
    Rb = np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)    # Z_v -> -X, Y_v -> Y, X_v -> Z
    place(bm, M(Rb, (xL, -100.0, 130.0)), "battery_mount", 20, (-60, 0, 0), sku="1209-0001-0001")
    bt = vendor_proto("v_battery", "3100-0012-0020", color_override=M_BATT)
    Rbt = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)    # X_v -> Y, Y_v -> Z, Z_v -> X (Z_v<0 = наружу)
    # центр батареи: X_v -100.7..124.3 (центр 11.8), Y_v -20.7..23.6 (центр 1.45), Z_v -45.8..0
    t = np.array([xL - 8.0, -100.0, 130.0]) - Rbt @ np.array([11.8, 1.45, 0.0])
    place(bt, M(Rbt, t), "battery", 20, (-120, 0, 0), sku="3100-0012-0020")
    # выключатель Floodgate — слева сзади вверху, клавиша наружу
    sw = vendor_proto("v_switch", "3103-0005-0001")
    Rs = np.array([[0, 0, -1], [1, 0, 0], [0, -1, 0]], float)
    t = np.array([xL - 8.2, -186.0, 286.0])
    place(sw, M(Rs, t), "power_switch", 20, (-60, 0, 0), sku="3103-0005-0001")
    # Limelight 3A — справа сзади вверху, объектив назад-вверх 20°
    ll = vendor_proto("v_ll", "3122-0002-0001")
    c, s = math.cos(math.radians(20)), math.sin(math.radians(20))
    Rll = np.array([[-1, 0, 0], [0, -c, s], [0, s, c]], float).T
    Rll = np.column_stack([(-1, 0, 0), (0, -c, s), (0, s, c)])
    t = np.array([xR + 40.0, -203.0, 272.0]) - Rll @ np.array([79.5, 8.8, 16.2])
    place(ll, M(Rll, t), "limelight", 21, (0, -70, 30), sku="3122-0002-0001")
    llm = cq_proto("ll_mount", ll_mount(), M_PRINT, "PRINT-LL-MOUNT", "Кронштейн Limelight (печать)")
    place(llm, np.eye(4), "ll_mount", 21, (40, -30, 0))
    # датчик цвета — снаружи левой стенки дорожки, смотрит в дорожку
    cs = vendor_proto("v_cs", "REV-31-1557")
    Dy, Dz = R.D
    Ny, Nz = R.N
    Rc = np.column_stack([(0, Dy, Dz), (-1, 0, 0), (0, Ny, Nz)])   # X_v -> D, Y_v -> -X, Z_v -> N
    y0, z0 = R.ramp_pt(172.0, 18.0)
    t = np.array([-R.LANE_HALF - 1.6, y0, z0])
    place(cs, M(Rc, t), "color_sensor", 21, (-60, 0, 0), sku="REV-31-1557")


def ll_mount():
    xR = XO
    base = cq.Workplane("XY").box(4, 40, 64, centered=False).translate((xR, -206, 236))
    shelf = cq.Workplane("XY").box(60, 8, 30, centered=False).translate((xR, -206, 248))
    m = base.union(shelf)
    for zz in (240, 256, 288):
        for yy in (-200, -184):
            m = m.cut(cq.Workplane("YZ").center(yy, zz).circle(2.1).extrude(8).translate((xR - 1, 0, 0)))
    return m


SIGN_L, SIGN_H, SIGN_T = 230.0, 66.0, 3.0      # табличка: R402 ≥ 165,1 × 63,5 мм
SIGN_DIGIT_H = 48.0                            # R403: 57 ± 12,7 мм (2,25″ ± 0,5″)
SIGN_Y = (-40.0, 176.0)                        # стойки в отверстиях сетки: столбцы 22 и 49
SIGN_Z = 272.0                                 # ряд 25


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
    f_reach, s_ball1, s_finger, pivot = R.gate_geometry()
    ball = cq.Workplane("XY").sphere(R.BALL_R)
    for k in range(5):
        ball = ball.cut(cq.Workplane("XY").circle(7).extrude(80, both=True).rotate((0, 0, 0), (1, 0, 0), 36 * k)
                        .rotate((0, 0, 0), (0, 0, 1), 72 * k))
    bp = cq_proto("pollen", ball, M_POLLEN, "POLLEN", "POLLEN")
    for k in range(4):
        y, z = R.ramp_pt(s_ball1 + 71.1 * k, R.BALL_R)
        place(bp, M(t=(0, y, z)), f"pollen_{k + 1}", 23, (0, 60 + 30 * k, 120), sku="POLLEN", label=k == 0)


def build_kit_only():
    """детали из списка покупок, которых нет на роботе (только для миниатюр) — шаг 99"""
    dh = vendor_proto("v_dh", "REV-31-1596")
    place(dh, M(t=(0, 0, -2000)), "driver_hub", 99, sku="REV-31-1596", label=False)


def build_all():
    build_chassis()
    build_plates()
    build_brackets_and_standoffs()
    build_ramp()
    build_conveyor()
    build_intake()
    build_conveyor_motor()
    build_flywheel()
    build_gate()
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
REMAP = {8: 6, 9: 8, 10: 9, 11: 10, 12: 11, 13: 12, 14: 13, 15: 14, 16: 15, 17: 16, 18: 17, 19: 18, 20: 19, 21: 20, 23: 22}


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
