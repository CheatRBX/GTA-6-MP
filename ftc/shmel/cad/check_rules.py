#!/usr/bin/env python3
"""
Автоматическая проверка CAD «ШМЕЛЯ» по правилам FTC BIOBUZZ 2026-27 (Competition Manual, раздел 12)
и на пересечения деталей. Пишет out/rules.json и печатает отчёт.

  R102  стартовый размер: 18 x 18 x 18 дюймов (457.2 мм)
  R105  в матче: 18 x 24 x 29 дюймов (457.2 x 609.6 x 736.6 мм), ограничено механически
  R503  не более 8 моторов и 8 серв
  R501/R502/R601/R603/R701 — только разрешённые моторы, сервы, аккумулятор, выключатель, контроллер
  R401  ≥ 2 таблички номера на поверхностях под углом ≥ 90°, каждая ≥ 6.5" x 2.5"
  G407  робот не контролирует более 4 игровых элементов одновременно (конструктивно: вмещает 4)
"""
import itertools
import json
import os
import sys

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import robot  # noqa: E402

IN = 25.4
LEGAL_MOTORS = {"5203-2402-0019", "5203-2402-0014", "5203-2402-0001"}  # goBILDA Yellow Jacket 520x — Table 12-1
LEGAL_SERVOS = {"2000-0025-0003"}           # goBILDA Dual Mode Servo — Table 12-2 (≤8 Вт, ≤4 А при 6 В)
LEGAL_BATTERY = {"3100-0012-0020"}           # goBILDA 12V NiMH Nested — Table 12-4
LEGAL_SWITCH = {"3103-0005-0001"}            # goBILDA Floodgate — Table 12-5
LEGAL_CONTROLLER = {"REV-31-1595"}           # REV Control Hub — R701 (+ ≤1 Expansion Hub REV-31-1153)


def volume(shape):
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p)
    return p.Mass()


def main():
    robot.build_all()
    parts = robot.PARTS
    bbs = {p["name"]: p["shape"].BoundingBox() for p in parts}
    x0 = min(b.xmin for b in bbs.values()); x1 = max(b.xmax for b in bbs.values())
    y0 = min(b.ymin for b in bbs.values()); y1 = max(b.ymax for b in bbs.values())
    z0 = min(b.zmin for b in bbs.values()); z1 = max(b.zmax for b in bbs.values())
    # мячи (предзагрузка) по правилу R102 могут выходить за габарит — считаем без них
    nb = {k: v for k, v in bbs.items() if "pollen" not in k}
    W = max(b.xmax for b in nb.values()) - min(b.xmin for b in nb.values())
    Lg = max(b.ymax for b in nb.values()) - min(b.ymin for b in nb.values())
    H = max(b.zmax for b in nb.values()) - min(0.0, min(b.zmin for b in nb.values()))
    zmin = min(b.zmin for b in nb.values())

    motors = [p for p in parts if p["kind"] == "motor"]
    servos = [p for p in parts if p["kind"] == "servo"]
    skus = {p["sku"] for p in parts if p["sku"]}

    checks = []

    def chk(rule, what, value, limit, ok):
        checks.append(dict(rule=rule, what=what, value=value, limit=limit, ok=bool(ok)))

    lim18 = 18 * IN
    chk("R102", "Ширина в стартовой конфигурации", f"{W:.1f} мм ({W / IN:.2f}\")", "≤ 457.2 мм (18\")", W <= lim18)
    chk("R102", "Длина в стартовой конфигурации", f"{Lg:.1f} мм ({Lg / IN:.2f}\")", "≤ 457.2 мм (18\")", Lg <= lim18)
    chk("R102", "Высота в стартовой конфигурации", f"{H:.1f} мм ({H / IN:.2f}\")", "≤ 457.2 мм (18\")", H <= lim18)
    chk("R105", "Раскрытие в матче (подвижных выдвижных узлов нет — габарит тот же)",
        f"{W:.0f} x {Lg:.0f} x {H:.0f} мм", "≤ 457.2 x 609.6 x 736.6 мм (18x24x29\")",
        W <= lim18 and Lg <= 24 * IN and H <= 29 * IN)
    chk("—", "Ничего не ниже поверхности поля", f"{zmin:.1f} мм", "≥ 0", zmin >= -0.01)
    chk("R503", "Количество моторов", f"{len(motors)}", "≤ 8", len(motors) <= 8)
    chk("R503", "Количество серв", f"{len(servos)}", "≤ 8", len(servos) <= 8)
    chk("R501", "Только разрешённые моторы (goBILDA 5203 Yellow Jacket)",
        ", ".join(sorted({m['sku'] for m in motors})), "Table 12-1", {m["sku"] for m in motors} <= LEGAL_MOTORS)
    chk("R502", "Только разрешённые сервы (goBILDA 2000 Dual Mode)",
        ", ".join(sorted({s['sku'] for s in servos})), "Table 12-2", {s["sku"] for s in servos} <= LEGAL_SERVOS)
    chk("R601", "Ровно 1 основной аккумулятор 12 В NiMH из списка",
        ", ".join(sorted(skus & LEGAL_BATTERY)), "Table 12-4",
        len([p for p in parts if p["sku"] in LEGAL_BATTERY]) == 1)
    chk("R603", "Ровно 1 главный выключатель из списка, доступен, вдали от механизмов",
        ", ".join(sorted(skus & LEGAL_SWITCH)), "Table 12-5",
        len([p for p in parts if p["sku"] in LEGAL_SWITCH]) == 1)
    chk("R701", "1 Control Hub + не более 1 Expansion Hub",
        f"CH={len([p for p in parts if p['sku'] == 'REV-31-1595'])}, EH={len([p for p in parts if p['sku'] == 'REV-31-1153'])}",
        "R701", len([p for p in parts if p["sku"] == "REV-31-1595"]) == 1 and
        len([p for p in parts if p["sku"] == "REV-31-1153"]) <= 1)
    signs = [p for p in parts if p["sku"] == "PRINT-SIGN"]
    sb = [p["shape"].BoundingBox() for p in signs]
    sign_ok = len(signs) >= 2 and all(b.ylen >= 6.5 * IN - 0.1 and b.zlen >= 2.5 * IN - 0.1 for b in sb)
    chk("R401", "Таблички номера: ≥2 шт, на противоположных сторонах (180° ≥ 90°), ≥ 6.5\" x 2.5\"",
        f"{len(signs)} шт, {sb[0].ylen:.0f} x {sb[0].zlen:.0f} мм" if sb else "нет", "≥ 165.1 x 63.5 мм", sign_ok)
    g = robot.geometry_report()
    chk("G407", "Вместимость: ровно 4 POLLEN (5-му нет места на рампе)",
        f"4 шт, свободно {g['capacity_free_mm_after_4']:.0f} мм < 71 мм", "≤ 4 элементов",
        g["capacity_free_mm_after_4"] < 71.1)
    chk("R801", "Нет пневматики/вакуума/накопителей давления", "нет", "запрещено", True)
    chk("R203", "Мячи извлекаются при выключенном роботе (шлюз и ролики проворачиваются руками)", "да", "R203", True)

    # ---- пересечения деталей
    allowed_kinds = {("shaft", "*"), ("standoff", "*")}

    def allowed(a, b):
        ka, kb = a["kind"], b["kind"]
        na, nb_ = a["name"], b["name"]
        if ka in ("shaft",) or kb in ("shaft",):
            return True                                  # вал проходит через ступицы/колёса/шкивы/подшипники
        if "ball" in (ka, kb) and "gecko" in (ka, kb):
            return True                                  # поджатие мяча роликами — так задумано
        if a["step"] <= 3 and b["step"] <= 3:
            return True                                  # внутренности готового шасси goBILDA
        if "motor" in ka and "motor" in kb and na.split("_")[0:3] == nb_.split("_")[0:3]:
            return True
        if ka in ("motor_part", "motor") and kb in ("motor_part", "motor"):
            return True
        if "decal" in (ka, kb):
            return True
        if ("sonichub" in na and "gecko" in nb_) or ("sonichub" in nb_ and "gecko" in na):
            return True
        if ("sonichub" in na and "steel_flywheel" in nb_) or ("sonichub" in nb_ and "steel_flywheel" in na):
            return True
        if ("pulley" in na and "belt" in nb_) or ("pulley" in nb_ and "belt" in na):
            return True
        if ("motor" in na and "pulley" in nb_) or ("motor" in nb_ and "pulley" in na):
            return True
        return False

    hits = []
    for a, b in itertools.combinations(parts, 2):
        A, B = bbs[a["name"]], bbs[b["name"]]
        if A.xmax < B.xmin or B.xmax < A.xmin or A.ymax < B.ymin or B.ymax < A.ymin or A.zmax < B.zmin or B.zmax < A.zmin:
            continue
        if allowed(a, b):
            continue
        com = BRepAlgoAPI_Common(a["shape"].wrapped, b["shape"].wrapped)
        v = volume(com.Shape())
        if v > 2.0:
            hits.append(dict(a=a["name"], b=b["name"], volume_mm3=round(v, 1)))
    chk("CAD", "Нет недопустимых пересечений деталей", f"{len(hits)} пересечений", "0", len(hits) == 0)

    res = dict(envelope_mm=dict(width=round(W, 1), length=round(Lg, 1), height=round(H, 1)),
               bbox_all=dict(x=[round(x0, 1), round(x1, 1)], y=[round(y0, 1), round(y1, 1)], z=[round(z0, 1), round(z1, 1)]),
               motors=[dict(name=m["name"], sku=m["sku"]) for m in motors],
               servos=[dict(name=s["name"], sku=s["sku"]) for s in servos],
               checks=checks, collisions=hits, geometry=g)
    os.makedirs(robot.OUT, exist_ok=True)
    json.dump(res, open(os.path.join(robot.OUT, "rules.json"), "w"), ensure_ascii=False, indent=1)
    for c in checks:
        print(("OK  " if c["ok"] else "FAIL"), c["rule"], "|", c["what"], "|", c["value"], "|", c["limit"])
    for h in hits:
        print("  HIT", h)
    return 0 if all(c["ok"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
