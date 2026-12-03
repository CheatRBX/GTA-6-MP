#!/usr/bin/env python3
"""
STL всех печатных деталей ШМЕЛЯ -> out/stl/*.stl + out/stl/index.json
Геометрия берётся из той же сборки, что и инструкция (assembly.py), поэтому детали точно встают по месту.
Запуск: python export_stl.py
"""
import glob
import hashlib
import json
import os
import sys
from collections import OrderedDict

import cadquery as cq
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.StlAPI import StlAPI_Writer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly as A  # noqa: E402
import geom  # noqa: E402

STL = os.path.join(HERE, "out", "stl")

# имя файла и пояснение для каждого прототипа печатной детали
FILES = OrderedDict([
    ("bracket", ("plate_bracket", "Уголок стенки: стенка → рама Strafer")),
    ("lip_hanger", ("lip_hanger", "Держатель губы рампы")),
    ("chute", ("chute", "Колено подачи: мяч огибает R1 и уходит вверх")),
    ("turret_deck", ("turret_deck", "Плита турели (держит подшипник 120 мм)")),
    ("deck_bracket", ("deck_bracket", "Уголок плиты турели → боковая пластина")),
    ("turret_base", ("turret_ring_gear", "Поворотное основание с венцом MOD 0.8, 190 зуб.")),
    ("turret_clamp", ("turret_clamp_tab", "Лапка под внутреннее кольцо подшипника")),
    ("cheek_bracket", ("cheek_bracket", "Уголок щеки → основание")),
    ("hood_rib", ("hood_rib", "Ребро капота")),
    ("gate_finger", ("gate_paddle", "Лопатка шлюза")),
    ("roof", ("roof_honeycomb", "Крыша турели с сотами")),
    ("ll_mount", ("limelight_mount", "Кронштейн Limelight 3A на турели")),
    ("sign", ("sign_plate", "Табличка номера (основа)")),
])


def chute_clip():
    """Клипса стенки дорожки/воронки: уголок 16×16×12 мм, толщина 2,4 мм, пазы под M4 подгоняются по месту."""
    t, w, L = 2.4, 12.0, 16.0
    c = (cq.Workplane("XY").box(L, w, t, centered=(False, True, False))
         .union(cq.Workplane("XY").box(t, w, L, centered=(False, True, False))))
    c = c.cut(cq.Workplane("XY").center(10, 0).slot2D(12.4, 4.4, 0).extrude(t))
    c = c.cut(cq.Workplane("YZ").center(0, 10).slot2D(12.4, 4.4, 90).extrude(t))
    return c.val().wrapped


def write_stl(shape, path):
    BRepMesh_IncrementalMesh(shape, 0.03, False, 0.2, True)
    w = StlAPI_Writer()
    w.ASCIIMode = False
    if not w.Write(shape, path):
        raise RuntimeError(path)


def signature(shape):
    xs = geom.bbox(shape)
    dims = sorted(round(xs[i + 3] - xs[i], 1) for i in range(3))
    return hashlib.md5(json.dumps([dims, round(geom.area(shape), 0)]).encode()).hexdigest()[:10]


def main():
    A.build_all()
    os.makedirs(STL, exist_ok=True)
    for f in glob.glob(os.path.join(STL, "*.stl")):
        os.remove(f)
    qty = {}
    for it in A.INST:
        if it["step"] < 99:
            qty[it["proto"]] = qty.get(it["proto"], 0) + 1
    # группы одинаковой геометрии; левые и правые детали не смешиваем (зеркальные копии напечатать нельзя),
    # кроме табличек — они симметричны
    groups = OrderedDict()
    for key, p in A.PROTOS.items():
        if not (p.sku or "").startswith("PRINT-") or key not in qty or key.endswith("_num"):
            continue
        base = next((v for k, v in FILES.items() if key.startswith(k)), None)
        if base is None:
            continue
        side = "" if base[0] == "sign_plate" else ("_L" if "_L" in key else "_R" if "_R" in key else "")
        g = groups.setdefault((base[0], side, signature(p.shape)), dict(base=base, side=side, keys=[], qty=0, p=p))
        g["keys"].append(key)
        g["qty"] += qty[key]
    index = []
    variants = {}
    for (b0, side, _), g in groups.items():
        variants.setdefault((b0, side), []).append(g)
    for (b0, side), gs in variants.items():
        for n, g in enumerate(gs):
            fname = f"{b0}{side}{('_' + 'abcdefgh'[n]) if len(gs) > 1 else ''}.stl"
            write_stl(g["p"].shape, os.path.join(STL, fname))
            index.append(dict(file=fname, sku=g["p"].sku, name=g["base"][1] + (" (левый)" if side == "_L" else
                                                                            " (правый)" if side == "_R" else ""),
                              qty=g["qty"], proto=",".join(g["keys"])))
    # таблички: 4 шт. (2 красные + 2 синие), цифры — отдельным телом для печати вторым цветом
    for e in index:
        if e["sku"] == "PRINT-SIGN":
            e["qty"] = 4
            e["name"] = "Табличка номера: основа, 2 красные + 2 синие"
    num = next((p for k, p in A.PROTOS.items() if k.endswith("_num")), None)
    if num is not None:
        write_stl(num.shape, os.path.join(STL, "sign_digits.stl"))
        index.append(dict(file="sign_digits.stl", sku="PRINT-SIGN", name="Цифры номера (белые), вторым цветом", qty=4,
                          proto="sign_num"))
    write_stl(chute_clip(), os.path.join(STL, "chute_clip.stl"))
    index.append(dict(file="chute_clip.stl", sku="PRINT-CHUTE-CLIP", name="Клипса стенки воронки", qty=4,
                      proto="chute_clip"))
    json.dump(index, open(os.path.join(STL, "index.json"), "w"), ensure_ascii=False, indent=1)
    for e in index:
        print(f"{e['qty']:>3}× {e['file']:<28} {e['name']}")


if __name__ == "__main__":
    main()
