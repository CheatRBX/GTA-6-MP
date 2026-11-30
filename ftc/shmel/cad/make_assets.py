#!/usr/bin/env python3
"""Шаблоны сверловки 1:1 (SVG), STL печатных деталей, таблица деталей по шагам."""
import json
import os
import sys

import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import robot  # noqa: E402

OUT = robot.OUT
STL = os.path.join(OUT, "stl")


def drill_svg(side):
    """Пластина 1116-0232-0424, вид СНАРУЖИ робота. Масштаб 1:1 (печатать 100%)."""
    W, H = 424.0, 232.0
    m = 18.0
    holes = robot.DRILL[side]
    # u — вдоль Y (0 = задний край), v — вверх от нижнего края. Вид снаружи: справа — перед у правой пластины,
    # у левой пластины перед — слева.
    def uv(y, z):
        u = y - robot.PL_Y0
        v = z - robot.PL_Z0
        if side == "L":
            u = W - u
        return u, v
    s = []
    s.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W + 2 * m}mm" height="{H + 2 * m + 40}mm" '
             f'viewBox="{-m} {-m - 30} {W + 2 * m} {H + 2 * m + 40}" font-family="Arial, sans-serif">')
    s.append(f'<rect x="{-m}" y="{-m - 30}" width="{W + 2 * m}" height="{H + 2 * m + 40}" fill="white"/>')
    s.append(f'<text x="0" y="-18" font-size="7" font-weight="bold">ШАБЛОН СВЕРЛОВКИ — {"ЛЕВАЯ" if side == "L" else "ПРАВАЯ"} '
             f'пластина 1116-0232-0424, вид СНАРУЖИ робота. Печатать в масштабе 100% (1:1), лист A3 или 2 листа A4.</text>')
    s.append(f'<text x="0" y="-9" font-size="5">Красные кружки — рассверлить существующее отверстие сетки до Ø14 мм '
             f'(ступенчатым сверлом). Проверка масштаба: линейка ниже = 100 мм.</text>')
    s.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="none" stroke="black" stroke-width="0.4"/>')
    # сетка 8 мм
    for i in range(53):
        for j in range(29):
            x = 4 + 8 * i
            y = H - (4 + 8 * j)
            s.append(f'<circle cx="{x}" cy="{y}" r="2" fill="none" stroke="#9aa" stroke-width="0.25"/>')
    arrow_right = side == "R"
    ax = W - 60 if arrow_right else 60
    s.append(f'<text x="{ax}" y="{H + 12}" font-size="7" font-weight="bold" text-anchor="middle">'
             f'{"ПЕРЕД (интейк) →" if arrow_right else "← ПЕРЕД (интейк)"}</text>')
    s.append(f'<text x="{W / 2}" y="{H + 12}" font-size="5" text-anchor="middle">нижний край стоит на раме Strafer</text>')
    for name, (y, z) in holes:
        u, v = uv(y, z)
        x, yy = u, H - v
        col = int(round((u - 4) / 8)) + 1
        row = int(round((v - 4) / 8)) + 1
        s.append(f'<circle cx="{x}" cy="{yy}" r="7" fill="rgba(220,30,30,0.15)" stroke="#d00" stroke-width="0.6"/>')
        s.append(f'<line x1="{x - 9}" y1="{yy}" x2="{x + 9}" y2="{yy}" stroke="#d00" stroke-width="0.3"/>')
        s.append(f'<line x1="{x}" y1="{yy - 9}" x2="{x}" y2="{yy + 9}" stroke="#d00" stroke-width="0.3"/>')
        label = {"FR": "FR интейк", "R1": "R1", "R2": "R2", "R3": "R3", "FW": "флайвил", "M_FR": "мотор интейка",
                 "M_CV": "мотор конвейера", "M_FW": "мотор флайвила"}[name]
        anchor, tx = ("end", x - 9) if x > W - 120 else ("start", x + 9)
        s.append(f'<text x="{tx}" y="{yy - 8}" font-size="4.2" fill="#a00" text-anchor="{anchor}">{label}: столбец {col}, ряд {row}</text>')
    # линейка 100 мм
    s.append(f'<line x1="0" y1="{H + 22}" x2="100" y2="{H + 22}" stroke="black" stroke-width="0.6"/>')
    for k in range(11):
        s.append(f'<line x1="{10 * k}" y1="{H + 20}" x2="{10 * k}" y2="{H + 24}" stroke="black" stroke-width="0.3"/>')
    s.append(f'<text x="104" y="{H + 24}" font-size="4.5">100 мм</text>')
    s.append(f'<text x="{W}" y="{H + 24}" font-size="4" text-anchor="end">Столбцы считаем от '
             f'{"правого" if side == "L" else "левого"} края на этом виде (от заднего края пластины), ряды — снизу. '
             f'Сетка: 53 x 29 отверстий, шаг 8 мм.</text>')
    s.append('</svg>')
    return "\n".join(s)


def main():
    robot.build_all()
    os.makedirs(STL, exist_ok=True)
    for side in ("L", "R"):
        open(os.path.join(OUT, f"drill_template_{side}.svg"), "w").write(drill_svg(side))
    done = set()
    for p in robot.PARTS:
        sku = p["sku"] or ""
        if not sku.startswith("PRINT"):
            continue
        key = p["name"].replace("_L", "").replace("_R", "")
        if key in done:
            continue
        done.add(key)
        fn = os.path.join(STL, f"{sku.lower().replace('print-', '')}.stl")
        cq.exporters.export(cq.Workplane().add(p["shape"]), fn, tolerance=0.05, angularTolerance=0.1)
        print("stl", fn)
    # таблица: шаг -> артикулы
    per = {}
    for p in robot.PARTS:
        if p["kind"] in ("decal", "motor_part", "wheel_part"):
            continue
        per.setdefault(p["step"], {}).setdefault(p["sku"] or "—", 0)
        per[p["step"]][p["sku"] or "—"] += 1
    json.dump(per, open(os.path.join(OUT, "parts_by_step.json"), "w"), ensure_ascii=False, indent=1)
    print("ok")


if __name__ == "__main__":
    main()
