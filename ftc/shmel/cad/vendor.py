#!/usr/bin/env python3
"""
Кэш STEP-моделей производителей (goBILDA, REV).

  python vendor.py fetch   — скачать STEP (zip) с сайтов производителей в cad/vendor/
  python vendor.py cache   — прочитать STEP (XCAF, с цветами деталей и граней) и сохранить
                             cad/vendor/cache/<SKU>.brep + <SKU>.json (быстрая загрузка)

Файлы производителей в репозиторий не кладём (их лицензия — у производителя): они
скачиваются этим скриптом. Все размеры и посадки в сборке — из этих файлов.
"""
import glob
import io
import json
import math
import os
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "vendor")
CACHE = os.path.join(VENDOR, "cache")

GOBILDA = [
    "3209-0001-0007",                      # Strafer Chassis Kit (104mm GripForce)
    "1116-0232-0424", "1117-0216-0352", "1117-0088-0352", "1117-0040-0352",
    "1204-0001-0002", "1516-4008-2640", "1501-0006-0240", "2106-4008-3120", "1611-0514-4008",
    "3613-4008-0048", "3632-0014-0072", "3613-0014-0096", "3628-0032-0082", "1309-0016-4008",
    "2923-1024-4008", "3422-4008-0020", "1906-0025-0032", "5203-2402-0014", "5203-2402-0001",
    "5203-2402-0019", "2000-0025-0003", "3100-0012-0020", "1209-0001-0001", "3103-0005-0001",
    "3122-0002-0001", "2800-0004-0008", "2800-0004-0010", "2800-0004-0012", "2800-0004-0030",
    "2812-0004-0007", "2801-0004-0008",
    # v3: турель
    "1600-0001-0120", "2305-0025-0048", "1116-0088-0232", "2106-4008-1440", "1501-0006-0200",
]
REV = ["REV-31-1595", "REV-31-1153", "REV-31-1557", "REV-31-1596"]


def fetch():
    os.makedirs(VENDOR, exist_ok=True)
    for sku in GOBILDA:
        d = os.path.join(VENDOR, sku)
        if glob.glob(os.path.join(d, "**", "*.[sS][tT][eEpP]*"), recursive=True):
            continue
        url = f"https://www.gobilda.com/content/step_files/{sku}.zip"
        data = subprocess.run(["curl", "-sSL", "--max-time", "180", url], capture_output=True).stdout
        os.makedirs(d, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(data)).extractall(d)
        print("ok", sku)
    for sku in REV:
        d = os.path.join(VENDOR, sku)
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, sku + ".STEP")
        if not os.path.exists(f):
            subprocess.run(["curl", "-sSL", "--max-time", "180", "-o", f,
                            f"https://www.revrobotics.com/content/cad/{sku}.STEP"], check=True)
            print("ok", sku)


def step_file(sku):
    fs = [f for f in glob.glob(os.path.join(VENDOR, sku, "**", "*"), recursive=True)
          if f.lower().endswith((".step", ".stp"))]
    assert fs, f"нет STEP для {sku}: запустите python vendor.py fetch"
    return sorted(fs, key=len)[0]


# ------------------------------------------------------------------ чтение XCAF
def read_xcaf(path):
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorSurf, XCAFDoc_ColorGen
    from OCP.TDF import TDF_LabelSequence, TDF_Label
    from OCP.TopLoc import TopLoc_Location
    from OCP.Quantity import Quantity_ColorRGBA
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE
    from OCP.TDataStd import TDataStd_Name

    doc = TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))
    r = STEPCAFControl_Reader()
    r.SetColorMode(True)
    r.SetNameMode(True)
    r.ReadFile(path)
    r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def col(lab=None, shape=None):
        c = Quantity_ColorRGBA()
        for t in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen):
            if lab is not None and type(ct).GetColor_s(lab, t, c):
                r_ = c.GetRGB()
                return (r_.Red(), r_.Green(), r_.Blue(), c.Alpha())
            if shape is not None and ct.GetColor(shape, t, c):
                r_ = c.GetRGB()
                return (r_.Red(), r_.Green(), r_.Blue(), c.Alpha())
        return None

    def name(lab):
        n = TDataStd_Name()
        if lab.FindAttribute(TDataStd_Name.GetID_s(), n):
            return n.Get().ToExtString()
        return ""

    out = []

    def leaf(lab, loc, inh, nm):
        shape = st.GetShape_s(lab)
        c0 = col(lab, shape) or inh
        ex = TopExp_Explorer(shape, TopAbs_SOLID)
        solids = []
        while ex.More():
            solids.append(ex.Current())
            ex.Next()
        if not solids:
            return
        for s in solids:
            sc = col(None, s) or c0
            faces = []
            fx = TopExp_Explorer(s, TopAbs_FACE)
            k = 0
            while fx.More() and k < 3000:
                fc = col(None, fx.Current())
                faces.append(fc)
                fx.Next()
                k += 1
            out.append(dict(shape=s.Moved(loc), color=sc, faces=faces, name=nm or name(lab)))

    def rec(lab, loc, inh, nm):
        if st.IsAssembly_s(lab):
            comps = TDF_LabelSequence()
            st.GetComponents_s(lab, comps)
            for i in range(1, comps.Length() + 1):
                comp = comps.Value(i)
                ref = TDF_Label()
                st.GetReferredShape_s(comp, ref)
                c = col(comp, None) or inh
                rec(ref, loc.Multiplied(st.GetLocation_s(comp)), c, name(ref) or name(comp))
        else:
            leaf(lab, loc, inh, nm)

    free = TDF_LabelSequence()
    st.GetFreeShapes(free)
    for i in range(1, free.Length() + 1):
        lab = free.Value(i)
        rec(lab, TopLoc_Location(), None, name(lab))
    return out


def cache_one(sku, force=False):
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    from OCP.BRepTools import BRepTools
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    os.makedirs(CACHE, exist_ok=True)
    jb = os.path.join(CACHE, sku + ".json")
    if os.path.exists(jb) and not force:
        return
    items = read_xcaf(step_file(sku))
    comp = TopoDS_Compound()
    bld = BRep_Builder()
    bld.MakeCompound(comp)
    meta = []
    for it in items:
        bld.Add(comp, it["shape"])
        b = Bnd_Box()
        BRepBndLib.Add_s(it["shape"], b, True)
        x0, y0, z0, x1, y1, z1 = b.Get()
        fc = it["faces"]
        uniq = {c for c in fc if c}
        meta.append(dict(name=it["name"], color=it["color"],
                         faces=[None if c is None else [round(v, 4) for v in c] for c in fc] if len(uniq) > 1 or
                         (uniq and not it["color"]) else None,
                         bbox=[round(v, 3) for v in (x0, y0, z0, x1, y1, z1)]))
    BRepTools.Write_s(comp, os.path.join(CACHE, sku + ".brep"))
    allb = [m["bbox"] for m in meta]
    bb = [min(b[0] for b in allb), min(b[1] for b in allb), min(b[2] for b in allb),
          max(b[3] for b in allb), max(b[4] for b in allb), max(b[5] for b in allb)]
    json.dump(dict(sku=sku, source=os.path.relpath(step_file(sku), VENDOR), bbox=bb, solids=meta),
              open(jb, "w"), ensure_ascii=False)
    print(f"cache {sku}: {len(meta)} solids, bbox {[round(v, 1) for v in bb]}")


def load(sku):
    """-> (TopoDS_Compound, meta dict)"""
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Shape
    from OCP.BRepTools import BRepTools
    cache_one(sku)
    s = TopoDS_Shape()
    BRepTools.Read_s(s, os.path.join(CACHE, sku + ".brep"), BRep_Builder())
    return s, json.load(open(os.path.join(CACHE, sku + ".json")))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "cache"
    if cmd == "fetch":
        fetch()
    elif cmd == "cache":
        skus = sys.argv[2:] or (GOBILDA + REV)
        for s in skus:
            cache_one(s, force=len(sys.argv) > 2)
