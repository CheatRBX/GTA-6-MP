#!/usr/bin/env python3
"""
Собирает мануал v2 из выходных данных CAD:
  manual/index.html   — веб-версия (публикуется как Artifact)
  manual/print.html   — версия для печати -> ../SHMEL_Instruction_RU.pdf (make_pdf.js)
  ../SHMEL_Shopping_List.xlsx
Запуск: python build2.py   (нужны cad/out/*.json и manual/img/*)
"""
import base64
import html
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAD = os.path.join(HERE, "..", "cad")
OUT = os.path.join(CAD, "out")
sys.path.insert(0, HERE)
from steps import IMAGES, STEPS  # noqa: E402

E = html.escape
bom = json.load(open(os.path.join(OUT, "bom2.json")))
ins = json.load(open(os.path.join(OUT, "instructions.json")))
parts = json.load(open(os.path.join(OUT, "parts.json")))
rules = json.load(open(os.path.join(OUT, "rules.json")))
NAMES = json.load(open(os.path.join(CAD, "data", "part_names.json")))
env = ins["envelope"]
W, L, H = env["width"], env["length"], env["height"]
IMG = os.path.join(HERE, "img")
_stl = os.path.join(OUT, "stl", "index.json")
STL_INDEX = json.load(open(_stl, encoding="utf-8")) if os.path.exists(_stl) else []


def stl_line(sku):
    fs = [e for e in STL_INDEX if e["sku"] == sku]
    return ", ".join(f'{e["file"]} ×{e["qty"]}' for e in fs)

TOTAL_MIN = sum(s["t"] for s in STEPS)
acc = 0
for s in STEPS:
    s["a"] = round(100 * acc / TOTAL_MIN)
    acc += s["t"]
    s["b"] = round(100 * acc / TOTAL_MIN)
    s["w"] = 100 * s["t"] / TOTAL_MIN

THUMB_ALIAS = {"2822-0004-0008": "2800-0004-0008", "2822-0004-0010": "2800-0004-0010",
               "2822-0004-0012": "2800-0004-0012", "2811-0004-0007": "2812-0004-0007"}


def thumb(sku):
    s = THUMB_ALIAS.get(sku, sku)
    f = f"thumb_{s}.png"
    return f"img/{f}" if os.path.exists(os.path.join(IMG, f)) else None


def name(sku):
    return NAMES.get(sku, sku)


def fmt_money(v):
    return f"{v:,.2f}".replace(",", " ")


# ------------------------------------------------------------------ «Понадобится» по шагам
EXTRA_NEED = {
    9: [("2800-0004-0010", 2), ("PRINT-CHUTE-CLIP", 4), ("2800-0004-0008", 8), ("2812-0004-0007", 8)],
    10: [("2909-0101-0100", 1)],
    14: [("2800-0004-0010", 6), ("2800-0004-0012", 4), ("2812-0004-0007", 18)],
    15: [("2812-0004-0007", 3)],
    16: [("2800-0004-0010", 8), ("2812-0004-0007", 8)],
    18: [("2800-0004-0008", 18), ("2812-0004-0007", 8), ("1501-0006-0100", 4)],
    19: [("2800-0004-0008", 8), ("2812-0004-0007", 16)],
    20: [("2800-0004-0008", 4)],
    22: [("2909-0101-0100", 6)],
    23: [("2800-0004-0008", 8)],
}


def need_for_step(n):
    from collections import OrderedDict
    c = OrderedDict()
    for it in ins["instances"]:
        if it["step"] != n or "number" in it["name"]:
            continue
        sku = it["sku"] or it["proto"]
        if sku == "1117-0088-0352" and it["name"] == "hood_arc":
            continue
        c[sku] = c.get(sku, 0) + 1
    # крепёж и мелочь, которых нет в 3D-модели (их количество совпадает с bom2.py)
    for sku, q in EXTRA_NEED.get(n, []):
        c[sku] = c.get(sku, 0) + q
    if n == 5:
        c = OrderedDict([("1116-0232-0424", 2)])
    if n == 22:
        c = OrderedDict([("3802-0102-0300", 1), ("3805-0102-0150", 1), ("3802-1718-0300", 1),
                         ("3801-0613-0100", 3), ("3801-0709-0600", 3), ("2909-0101-0100", 20)])
    # винты/гайки — в конец
    return sorted(c.items(), key=lambda kv: (kv[0].startswith(("2800", "2812", "2822", "2811")), 0))


def nd_cards(n, cls="nd"):
    out = []
    for sku, q in need_for_step(n):
        t = thumb(sku)
        ph = "3D-печать" if sku.startswith("PRINT") else "стяжка" if sku.startswith("2909") else "кабель" if sku.startswith("38") else "—"
        im = f'<img src="{t}" alt="" loading="lazy">' if t else f'<span class="muted" style="font-size:.7rem">{ph}</span>'
        out.append(f'<div class="{cls}"><div class="th">{im}</div><span class="q">{q}×</span><span>{E(name(sku))}</span></div>')
    return "".join(out)


# ------------------------------------------------------------------ покупки
def buy_panel(sc):
    d = bom[sc]
    rows = d["rows"]
    groups = bom["groups"]
    lines = []
    for r in rows:
        if r["buy"]:
            lines.append(f"{r['sku']}\t{r['buy']}\t{name(r['sku'])}")
    order = "\n".join(lines)
    head = (f'<div class="totals"><div><span class="muted">{"Итого с нуля" if sc == "A" else "Докупить к набору"}</span><br>'
            f'<b>${fmt_money(d["grand"])}</b></div>'
            + ('<div><span class="muted">Набор FTC Starter Kit 2026–27</span><br><b>$899.99</b>'
               '<div class="muted" style="font-size:.8rem">для команд FTC — $674.99</div></div>' if sc == "B" else
               f'<div><span class="muted">Без пульта Driver Hub</span><br><b>${fmt_money(d["grand"] - 275)}</b></div>')
            + f'<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" type="button" data-copy="order{sc}">Скопировать список для заказа</button>'
            f'<a class="btn" style="text-decoration:none" href="shopping_{sc}.csv" download>Скачать CSV для Excel</a></div>'
            f'<pre id="order{sc}" hidden>{E(order)}</pre></div>')
    body = []
    for g, gname in groups.items():
        gr = [r for r in rows if r["group"] == g]
        if not gr:
            continue
        cards = []
        for r in gr:
            have = sc == "B" and r["buy"] == 0
            t = thumb(r["sku"])
            im = f'<img src="{t}" alt="" loading="lazy">' if t else '<span class="muted" style="font-size:.72rem">—</span>'
            packs = f"купить {r['buy']} уп. по {r['pack']}" if r["pack"] > 1 else f"купить {r['buy']}"
            buytxt = '<span class="chip kit">есть в наборе</span>' if have else f'<span class="buy">{packs}</span>'
            kit = f'<span class="chip kit">из набора {r["from_kit"]}</span>' if sc == "B" and r["from_kit"] and not have else ""
            note = f'<div class="why"><span class="chip note">замена</span> {E(r["note"])}</div>' if sc == "B" and r["note"] else ""
            price = f'${fmt_money(r["total"])}' if r["total"] else (f'${r["price"]:.2f}/шт' if r["price"] else "")
            cards.append(
                f'<div class="part{" have" if have else ""}"><div class="th">{im}</div><div style="min-width:0">'
                f'<div class="nm">{E(name(r["sku"]))}</div><div class="sku">{E(r["sku"])}</div>'
                f'<div class="row"><span>нужно {r["need"]}</span>{buytxt}{kit}<span class="num">{price}</span>'
                f'<a href="{E(r["url"])}" target="_blank" rel="noopener">магазин ↗</a></div>'
                f'<div class="why">{E(r["where"])}</div>{note}</div></div>')
        body.append(f'<div class="grp"><div class="grp-h"><h3>{E(gname)}</h3><span class="num">${fmt_money(d["totals"][g])}</span>'
                     f'</div><div class="cards">{"".join(cards)}</div></div>')
    return f'<div id="buy{sc}" class="grp"{" hidden" if sc == "B" else ""}>{head}{"".join(body)}</div>'


def printed_list():
    out = ['<div class="cards" style="margin-top:10px;grid-template-columns:repeat(auto-fill,minmax(200px,1fr))">']
    for p in bom["printed"]:
        t = thumb(p["id"])
        im = f'<img src="{t}" alt="" loading="lazy">' if t else ""
        st = stl_line(p["id"])
        st = f'<div class="sku">STL: {E(st)}</div>' if st else ""
        out.append(f'<div class="part"><div class="th">{im}</div><div style="min-width:0"><div class="nm">{p["qty"]}× {E(p["name"])}</div>'
                   f'{st}<div class="why">{E(p["why"])}</div></div></div>')
    out.append("</div>")
    return "".join(out)


# ------------------------------------------------------------------ шаги
DRILL_NAMES = {"FR": "Интейк FR", "R1": "Ролик R1", "M_IN": "Мотор подачи"}


def drill_table(side):
    rows = []
    for h in parts["drill"][side]:
        what = "вал мотора" if h["name"].startswith("M_") else "подшипник"
        rows.append(f'<tr><td>{DRILL_NAMES[h["name"]]}</td><td class="num">{h["col"]}</td><td class="num">{h["row"]}</td><td>{what}</td></tr>')
    return ('<table><thead><tr><th>Отверстие Ø14</th><th class="num">Столбец</th><th class="num">Ряд</th><th>Что ставим</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def drill_block(lazy=True):
    lz = ' loading="lazy"' if lazy else ""
    cols = []
    for side, lab in (("L", "Левая стенка"), ("R", "Правая стенка")):
        n = len(parts["drill"][side])
        word = "отверстие" if n == 1 else "отверстия" if n < 5 else "отверстий"
        cols.append(f'<div><h4>{lab} · {n} {word}</h4><div class="tbl">{drill_table(side)}</div>'
                    f'<img class="tpl" src="drill_A4_{side}.svg" alt="Шаблон 1:1: {lab.lower()}"{lz}></div>')
    f = ('<a href="SHMEL_Drill_Templates_A4.pdf" download>SHMEL_Drill_Templates_A4.pdf</a>' if lazy else
         '<code>SHMEL_Drill_Templates_A4.pdf</code>')
    return ('<div class="drill2">' + "".join(cols) + '</div><p class="muted" style="margin:6px 0 0;font-size:.85em">Столбец считаем от '
            f'<b>заднего</b> края пластины, ряд — от <b>нижнего</b>, оба с 1. Шаблоны 1:1 на A4 — файл {f}.</p>')


def drill_a4_svg(side):
    """Шаблон 1:1 на A4 (альбомная): вид снаружи робота, привязка к переднему и нижнему краю пластины."""
    holes = parts["drill"][side]
    B = 200.0                                    # нижний край пластины на листе (y, мм)
    if side == "R":                              # вид снаружи справа: перед робота — справа на листе
        F, px = 288.0, (lambda Y: 288.0 - (212 - Y))
    else:                                        # вид снаружи слева: перед — слева
        F, px = 9.0, (lambda Y: 9.0 + (212 - Y))
    py = lambda Z: B - (Z - 76)
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210" font-family="Arial, Helvetica, sans-serif">',
         '<rect width="297" height="210" fill="#fff"/>']
    g = []
    for i in range(53):
        for j in range(29):
            x, y = px(-208 + 8 * i), py(80 + 8 * j)
            if 4 <= x <= 293 and 22.5 <= y <= 206:
                g.append(f'<circle cx="{x:g}" cy="{y:g}" r="2"/>')
    o.append('<g fill="none" stroke="#8d96a0" stroke-width="0.25">' + "".join(g) + '</g>')
    far = 3.0 if side == "R" else 294.0
    o.append(f'<path d="M{F:g} 21 V{B:g} H{far:g}" fill="none" stroke="#14181d" stroke-width="0.5"/>')
    o.append(f'<path d="M{F:g} {B - 14:g} V{B:g} H{F + (-14 if side == "R" else 14):g}" fill="none" stroke="#14181d" stroke-width="1.1"/>')
    o.append(f'<text x="{(F + far) / 2:g}" y="{B + 4.2:g}" font-size="2.8" text-anchor="middle" fill="#14181d">НИЖНИЙ КРАЙ ПЛАСТИНЫ</text>')
    for h in holes:
        x, y = px(h["y"]), py(h["z"])
        o.append(f'<circle cx="{x:g}" cy="{y:g}" r="7" fill="#d32f2f" fill-opacity="0.08" stroke="#d32f2f" stroke-width="0.6"/>'
                 f'<path d="M{x - 9:g} {y:g} H{x + 9:g} M{x:g} {y - 9:g} V{y + 9:g}" stroke="#d32f2f" stroke-width="0.25"/>'
                 f'<circle cx="{x:g}" cy="{y:g}" r="0.6" fill="#d32f2f"/>')
        right = x + 50 < 293
        tx = x + 10 if right else x - 10
        anc = "start" if right else "end"
        what = "вал мотора" if h["name"].startswith("M_") else "подшипник"
        o.append(f'<rect x="{tx - (0 if right else 33):g}" y="{y - 5.2:g}" width="33" height="8.6" fill="#fff" fill-opacity="0.9"/>'
                 f'<text x="{tx:g}" y="{y - 1:g}" font-size="3.3" font-weight="700" fill="#d32f2f" text-anchor="{anc}">{DRILL_NAMES[h["name"]]} · Ø14</text>'
                 f'<text x="{tx:g}" y="{y + 2.6:g}" font-size="2.6" fill="#3a434d" text-anchor="{anc}">ст. {h["col"]}, ряд {h["row"]} · {what}</text>')
    lab = "ПРАВАЯ" if side == "R" else "ЛЕВАЯ"
    n = len(holes)
    tx0 = 9.0 if side == "R" else 36.0
    o.append(f'<text x="{tx0:g}" y="9" font-size="4.6" font-weight="700" fill="#14181d">{lab} стенка 1116-0232-0424 · шаблон сверловки 1:1 · вид снаружи</text>'
             f'<text x="{tx0:g}" y="15" font-size="2.9" fill="#3a434d">Печать в масштабе 100 % (без «по размеру страницы»). Наклейте на наружную сторону, совместите края и сетку.</text>'
             f'<text x="{tx0:g}" y="19.2" font-size="2.9" fill="#d32f2f">Красные кружки — рассверлить до Ø14 мм ступенчатым сверлом: {n} шт.</text>')
    # стрелка «ПЕРЕД»
    if side == "R":
        o.append('<text x="288" y="9" font-size="4.6" font-weight="700" text-anchor="end" fill="#14181d">ПЕРЕД →</text>')
    else:
        o.append('<text x="9" y="9" font-size="4.6" font-weight="700" fill="#14181d">← ПЕРЕД</text>')
    # линейка 100 мм
    rx = 186.0 if side == "R" else 190.0
    tk = "".join(f'<path d="M{rx + 10 * k:g} 14.5 V{17.5 if k % 5 == 0 else 16.3}" stroke="#14181d" stroke-width="0.25"/>' for k in range(11))
    o.append(f'<path d="M{rx:g} 17.5 H{rx + 100:g}" stroke="#14181d" stroke-width="0.4"/>{tk}'
             f'<text x="{rx + 50:g}" y="13.2" font-size="2.6" text-anchor="middle" fill="#14181d">проверка масштаба: здесь ровно 100 мм</text>')
    o.append('</svg>')
    return "".join(o)


def make_drill_templates():
    svgs = {}
    for side in ("L", "R"):
        svgs[side] = drill_a4_svg(side)
        open(os.path.join(HERE, f"drill_A4_{side}.svg"), "w", encoding="utf-8").write(svgs[side])
    html_ = ('<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>ШМЕЛЬ — шаблоны сверловки 1:1</title><style>'
             '@page{size:297mm 210mm;margin:0}html,body{margin:0;padding:0}.p{width:297mm;height:210mm;overflow:hidden;'
             'page-break-after:always;break-after:page}.p:last-child{page-break-after:auto;break-after:auto}svg{display:block}'
             f'</style></head><body><div class="p">{svgs["L"]}</div><div class="p">{svgs["R"]}</div></body></html>')
    open(os.path.join(HERE, "drill_print.html"), "w", encoding="utf-8").write(html_)


def step_html(s):
    n = s["n"]
    imgs = IMAGES.get(n, [])
    shots = ""
    if imgs:
        shots = (f'<div class="shots{" two" if len(imgs) > 1 else ""}">'
                 + "".join(f'<img src="img/step{n:02d}{x}.jpg" alt="Шаг {n}: {E(s["title"])}" loading="lazy" width="1400" height="1000">'
                           for x in imgs) + "</div>")
    warn = f'<div class="warn"><b>Внимание.</b> {s["warn"]}</div>' if s.get("warn") else ""
    src = f'<div class="src">Подробные рисунки: {E(s["src"])}</div>' if s.get("src") else ""
    extra = ""
    if s.get("drill"):
        extra = f'<div class="drill">{drill_block()}</div>'
    if s.get("wiring"):
        extra = f'<div class="drill">{WIRING_SVG}</div>'
    show = f'<button class="btn" type="button" data-show3d="{n}" style="margin-top:10px">Показать шаг в 3D</button>' if imgs else ""
    return f'''
<article class="step" id="step-{n}" data-step="{n}" data-w="{s["w"]:.3f}">
  <header class="step-h"><div class="step-n">{n}</div>
    <div><h3>{E(s["title"])}</h3><div class="step-meta"><span class="pct">{s["a"]} → {s["b"]}%</span><span>≈{s["t"]} мин</span><span>шаг {n} из 23</span></div></div>
    <label class="done-box"><input type="checkbox" id="done-{n}" data-done="{n}"> готово</label></header>
  <div class="need"><h4>Понадобится</h4>{nd_cards(n)}</div>
  {shots}
  <div class="step-b"><div><h4>Что делать</h4><ol class="do">{"".join(f"<li>{d}</li>" for d in s["do"])}</ol></div>
    <div><div class="check"><b>Проверка</b><ul>{"".join(f"<li>{c}</li>" for c in s["check"])}</ul></div>{warn}{src}{show}</div></div>
  {extra}
</article>'''


WIRING_SVG = '''<div class="svgwrap"><svg viewBox="0 0 920 560" role="img" aria-label="Схема проводки">
<rect class="wb" x="16" y="30" width="170" height="64" rx="8"/><text class="wt" x="28" y="56">Аккумулятор 12 В</text><text class="ws" x="28" y="76">3100-0012-0020</text>
<rect class="wb" x="226" y="30" width="170" height="64" rx="8"/><text class="wt" x="238" y="56">Выключатель Floodgate</text><text class="ws" x="238" y="76">3103-0005-0001</text>
<rect class="wb" x="436" y="30" width="130" height="64" rx="8"/><text class="wt" x="448" y="56">Y-разветвитель</text><text class="ws" x="448" y="76">3805-0102-0150</text>
<path class="wp" d="M186 62 H226"/><text class="ws" x="188" y="54">XT30</text><path class="wp" d="M396 62 H436"/>
<path class="wp" d="M566 52 H600 V90 H620"/><path class="wp" d="M566 72 H584 V350 H620"/>
<rect class="wb" x="620" y="30" width="284" height="250" rx="10"/><text class="wt" x="636" y="56" font-weight="600">Control Hub REV-31-1595</text>
<text class="ws" x="636" y="80">XT30 ← питание</text><text class="wt" x="636" y="106">Motor 0 — lf · энкодер 0</text><text class="wt" x="636" y="128">Motor 1 — lb · энкодер 1</text>
<text class="wt" x="636" y="150">Motor 2 — rf · энкодер 2</text><text class="wt" x="636" y="172">Motor 3 — rb · энкодер 3</text><text class="wt" x="636" y="198">Servo 0 — gate · Servo 1 — turret</text>
<text class="wt" x="636" y="220">I²C bus 1 — color</text><text class="wt" x="636" y="242">USB — limelight</text><text class="wt" x="636" y="264">RS485 → Expansion Hub</text>
<rect class="wb" x="620" y="320" width="284" height="160" rx="10"/><text class="wt" x="636" y="346" font-weight="600">Expansion Hub REV-31-1153</text>
<text class="ws" x="636" y="368">XT30 ← питание</text><text class="wt" x="636" y="394">Motor 0 — intake (+ R1)</text><text class="wt" x="636" y="416">Motor 1 — flywheel · энкодер 1</text>
<text class="wt" x="636" y="438">Motor 2 — свободен</text><text class="wt" x="636" y="460">Motor 3 — свободен</text>
<path class="wy" d="M894 280 V320"/><text class="ws" x="846" y="304">RS485</text>
<rect class="wb" x="16" y="140" width="250" height="110" rx="8"/><text class="wt" x="28" y="166">4 мотора шасси 5203-2402-0019</text><text class="ws" x="28" y="188">lf · lb · rf · rb</text>
<text class="ws" x="28" y="208">переходник 3801-0613-0100</text><text class="ws" x="28" y="228">энкодер 3801-0709-0600</text><path class="wn" d="M266 180 H500 V140 H620"/>
<rect class="wb" x="16" y="290" width="250" height="56" rx="8"/><text class="wt" x="28" y="314">Сервы шлюза и турели 2000-0025-0003</text><text class="ws" x="28" y="334">удлинители 3802-1718-0300 ×2</text><path class="wd" d="M266 318 H520 V194 H620"/>
<rect class="wb" x="16" y="364" width="250" height="56" rx="8"/><text class="wt" x="28" y="388">Датчик цвета REV-31-1557</text><text class="ws" x="28" y="408">кабель I²C из комплекта</text><path class="wd" d="M266 392 H540 V216 H620"/>
<rect class="wb" x="16" y="438" width="250" height="56" rx="8"/><text class="wt" x="28" y="462">Limelight 3A</text><text class="ws" x="28" y="482">USB-C → USB-A</text><path class="wd" d="M266 466 H560 V238 H620"/>
<rect class="wb" x="300" y="500" width="300" height="50" rx="8"/><text class="wt" x="312" y="522">Интейк/подача · флайвил (на турели)</text><text class="ws" x="312" y="541">5203-2402-0014 · 5203-2402-0001</text><path class="wn" d="M600 525 H610 V420 H620"/>
</svg></div>'''

PORTS = '''<div class="grid2">
<div class="card"><h3>Конфигурация в Driver Hub</h3><ul class="tight">
<li>Control Hub: Motor 0–3 → <code>lf</code> <code>lb</code> <code>rf</code> <code>rb</code> (goBILDA 5203)</li>
<li>Servo 0 → <code>gate</code>, Servo 1 → <code>turret</code></li><li>I²C bus 1 → <code>color</code> (REV Color Sensor V3)</li>
<li>USB → <code>limelight</code> (Limelight 3A, pipeline 0 — AprilTag 36h11)</li>
<li>Expansion Hub: Motor 0 → <code>intake</code>, Motor 1 → <code>flywheel</code></li>
<li>IMU Control Hub → <code>imu</code> (для удержания турели)</li></ul></div>
<div class="card"><h3>Правила проводки</h3><ul class="tight">
<li>1 аккумулятор и 1 главный выключатель из списков R601 и R603.</li>
<li>Хабы питаются только от аккумулятора через XT30 (R608), без преобразователей (R612).</li>
<li>12 В — 18 AWG, сигнальные — от 28 AWG (R609); «+» красный, «−» чёрный (R610).</li>
<li>Рама не проводит ток (R605). Имена Wi-Fi: <code>&lt;номер&gt;-RC</code> и <code>&lt;номер&gt;-DS</code> (R705).</li></ul></div></div>'''

CONTROLS = '''<div class="grid2">
<div class="card"><h3>Водитель — gamepad1</h3><ul class="tight"><li>Левый стик — езда и движение боком, правый X — поворот</li>
<li>RT — интейк (сам остановится на 4 мячах)</li><li>LT — реверс: выплюнуть мяч или NECTAR</li><li>LB — медленный режим</li></ul></div>
<div class="card"><h3>Оператор — gamepad2</h3><ul class="tight"><li>A — разогнать флайвил, B — остановить</li>
<li>X — автоприцел вкл/выкл: турель держит AprilTag и не теряет его при развороте робота</li>
<li>Правый стик X — ручной поворот турели (±30°), LB — турель в центр</li>
<li>RB — выстрел: 1 мяч, только когда флайвил на скорости (и цель в прицеле при автоприцеле)</li>
<li>Крестовина ↑/↓ — скорость ±100 об/мин. Готовность — вибрация геймпада</li></ul></div></div>'''

CHECKS = [
    ("Робот целиком входит в куб 18 × 18 × 18″ без нажима; ничего не выдвигается", "R102 R103"),
    ("Раскладных узлов нет — в матче габарит не больше стартового (≤ 18 × 24 × 29″)", "R105"),
    ("2 таблички на противоположных сторонах, фон цвета альянса ≥ 6,5 × 2,5″, белые цифры 44–70 мм (у нас 48)", "R401–R403"),
    ("Нет острых кромок: отверстия Ø14 и торцы поликарбоната зачищены", "R201"),
    ("6 моторов и 2 сервы — все из разрешённых списков, без доработок", "R501–R504"),
    ("Турель поворачивается на ±30° и не выходит за габарит; провода турели с запасом", "R102 R105"),
    ("1 аккумулятор 3100-0012-0020 с предохранителем 20 A, надёжно закреплён", "R601 R604"),
    ("Выключатель Floodgate доступен снаружи и далеко от механизмов", "R603"),
    ("Control Hub + 1 Expansion Hub, светодиоды видны", "R606 R701"),
    ("Провода 12 В — 18 AWG, красный «+», чёрный «−», без преобразователей", "R609–R612"),
    ("Нет пневматики и накопителей давления", "R801"),
    ("Выключенного робота можно снять с поля, мячи вынимаются руками", "R203"),
    ("Не больше 4 игровых элементов: датчик останавливает интейк на 4-м", "G407"),
    ("Wi-Fi: <номер>-RC и <номер>-DS; видео с камеры на пульт не передаётся", "R704 R705"),
]


def rules_rows():
    W_IN, L_IN, H_IN = W / 25.4, L / 25.4, H / 25.4
    rows = [
        ("R102", "Ширина в стартовой конфигурации", f"{W:.1f} мм ({W_IN:.2f}″)", "≤ 457.2 мм (18″)"),
        ("R102", "Длина", f"{L:.1f} мм ({L_IN:.2f}″)", "≤ 457.2 мм (18″)"),
        ("R102", "Высота", f"{H:.1f} мм ({H_IN:.2f}″)", "≤ 457.2 мм (18″)"),
        ("R105", "Габарит в матче (раскладных узлов нет)", f"{W:.0f} × {L:.0f} × {H:.0f} мм", "≤ 18 × 24 × 29″"),
        ("R503", "Моторы / сервы", "6 / 2", "≤ 8 / ≤ 8"),
        ("R501", "Моторы — goBILDA 5203 Yellow Jacket", "5203-2402-0019, -0014, -0001", "Table 12-1"),
        ("R502", "Серва — goBILDA 2000 Dual Mode", "2000-0025-0003", "Table 12-2"),
        ("R601", "1 аккумулятор 12 В NiMH из списка", "3100-0012-0020", "Table 12-4"),
        ("R603", "1 главный выключатель из списка", "3103-0005-0001", "Table 12-5"),
        ("R701", "1 Control Hub + не более 1 Expansion Hub", "CH=1, EH=1", "R701"),
        ("R401", "Таблички номера на противоположных сторонах", "2 шт., слева и справа", "≥ 2, угол ≥ 90°"),
        ("R402", "Фон таблички (красный/синий)", "230 × 66 мм", "≥ 165.1 × 63.5 мм"),
        ("R403", "Белые цифры номера: высота / поле вокруг", "48 мм / ≥ 8 мм", "44.5–69.9 мм / ≥ 6.35 мм"),
        ("G407", "Вмещает не больше 4 элементов", "4 (датчик останавливает интейк)", "≤ 4"),
        ("R801", "Пневматика, вакуум", "нет", "запрещено"),
        ("CAD", "Поворот турели ±30°: зазор до боковых стенок", f"{env['turret']['clearance']:.1f} мм", "> 0"),
    ]
    return "".join(f'<tr><td><code>{a}</code></td><td>{E(b)}</td><td class="num">{E(c)}</td><td class="num muted">{E(d)}</td>'
                   f'<td><span class="chipok">соответствует</span></td></tr>' for a, b, c, d in rows)


def checklist_html():
    return '<ul class="cl">' + "".join(
        f'<li><label><input type="checkbox" id="ins{i}"><span>{E(t)}</span><code>{r}</code></label></li>'
        for i, (t, r) in enumerate(CHECKS)) + "</ul>"


FILES = '''<div class="tbl"><table><thead><tr><th>Файл</th><th>Что это</th></tr></thead><tbody>
<tr><td><code>SHMEL_Instruction_RU.pdf</code></td><td>Эта инструкция для печати (A4)</td></tr>
<tr><td><code>SHMEL_Shopping_List.xlsx</code></td><td>Список покупок: «с нуля» и «докупить к набору», со ссылками</td></tr>
<tr><td><code>cad/out/shmel_detail_step.7z</code></td><td>Полная сборка STEP из официальных моделей goBILDA/REV: имена, цвета, шаги — для Onshape, Fusion 360, SolidWorks. Распаковать: Windows 11 или 7-Zip</td></tr>
<tr><td><code>cad/out/shmel_web.glb</code></td><td>3D-модель для просмотра (glTF)</td></tr>
<tr><td><code>cad/out/stl/</code></td><td>Печатные детали (STL), список — <code>index.json</code></td></tr>
<tr><td><code>SHMEL_Drill_Templates_A4.pdf</code></td><td>Шаблоны сверловки 1:1, 2 листа A4 (альбомная)</td></tr>
<tr><td><code>cad/assembly.py</code>, <code>cad/vendor.py</code></td><td>Сборка из STEP производителей (скачивает их сама)</td></tr>
<tr><td><code>cad/robot.py</code>, <code>cad/check_rules.py</code></td><td>Параметры и проверка правил</td></tr>
<tr><td><code>code/ShmelTeleOp.java</code></td><td>TeleOp для FTC SDK</td></tr></tbody></table></div>'''


def build_web():
    code = open(os.path.join(HERE, "..", "code", "ShmelTeleOp.java"), encoding="utf-8").read()
    code_block = (CONTROLS + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">'
                  '<span class="muted"><code>code/ShmelTeleOp.java</code> → TeamCode</span>'
                  '<button class="btn" type="button" data-copy="codeBlock">Скопировать код</button></div>'
                  f'<pre><code id="codeBlock">{E(code)}</code></pre>')
    steplist = "".join(f'<a href="#step-{s["n"]}" data-goto="{s["n"]}">{s["n"]}</a>' for s in STEPS)
    titles = json.dumps({s["n"]: s["title"] for s in STEPS}, ensure_ascii=False)
    page = open(os.path.join(HERE, "template2.html"), encoding="utf-8").read()
    rep = {
        "{{W}}": f"{W:.0f}", "{{L}}": f"{L:.0f}", "{{H}}": f"{H:.0f}",
        "{{W_IN}}": f"{W / 25.4:.1f}", "{{L_IN}}": f"{L / 25.4:.1f}", "{{H_IN}}": f"{H / 25.4:.1f}",
        "{{TOTAL_A}}": fmt_money(bom["A"]["grand"]).split(".")[0], "{{TOTAL_B}}": fmt_money(bom["B"]["grand"]).split(".")[0],
        "{{HOURS}}": f"{TOTAL_MIN / 60:.0f}", "{{BUY_A}}": buy_panel("A"), "{{BUY_B}}": buy_panel("B"),
        "{{PRINTED}}": printed_list(), "{{STEPLIST}}": steplist, "{{STEPS}}": "".join(step_html(s) for s in STEPS),
        "{{EXIT}}": "60", "{{SLOPE}}": f"{parts['params']['slope_deg']:.1f}",
        "{{FREE}}": f"{rules['geometry']['capacity_free_mm_after_4']:.0f}",
        "{{WIRING}}": WIRING_SVG + PORTS, "{{CODE_BLOCK}}": code_block, "{{RULES}}": rules_rows(),
        "{{CHECKLIST}}": checklist_html(), "{{FILES}}": FILES, "{{STEP_TITLES}}": titles,
    }
    for k, v in rep.items():
        page = page.replace(k, v)
    assert "{{" not in page, page[page.index("{{"):page.index("{{") + 50]
    open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(page)
    print("index.html", len(page) // 1024, "KB")


# ------------------------------------------------------------------ PDF (print.html)
def p_need(n):
    return nd_cards(n)


def p_step(s):
    n = s["n"]
    imgs = IMAGES.get(n, [])
    shots = ""
    if imgs:
        shots = (f'<div class="shots{" two" if len(imgs) > 1 else ""}">'
                 + "".join(f'<img src="img/step{n:02d}{x}.jpg">' for x in imgs) + "</div>")
    warn = f'<div class="warn"><b>Внимание.</b> {s["warn"]}</div>' if s.get("warn") else ""
    src = f'<div class="src">Рисунки набора: {E(s["src"])}</div>' if s.get("src") else ""
    extra = ""
    if s.get("drill"):
        extra = drill_block(lazy=False)
        shots = ""
    if s.get("wiring"):
        extra = f'<div class="svgwrap">{WIRING_SVG}</div><p class="muted" style="margin:0;font-size:8.5pt">Порты и имена в конфигурации — на странице «Программа».</p>'
    compact = " compact" if len(need_for_step(n)) > 6 else ""
    return f'''<div class="page{compact}">
<div class="bar"><div class="n">{n}</div><div class="t"><h2>{E(s["title"])}</h2><div class="meta">шаг {n} из 23 · ≈{s["t"]} мин</div>
<div class="prog"><i style="width:{s["b"]}%"></i></div></div><div class="pct">{s["a"]}→{s["b"]}%</div></div>
<div class="need"><h4>Понадобится</h4>{p_need(n)}</div>
{shots}{extra}
<div class="cols"><div><h4>Что делать</h4><ol class="do">{"".join(f"<li>{d}</li>" for d in s["do"])}</ol></div>
<div><div class="check"><b>Проверка</b><ul>{"".join(f"<li>{c}</li>" for c in s["check"])}</ul></div>{warn}{src}</div></div>
</div>'''


def p_buy(sc):
    d = bom[sc]
    rows = []
    for g, gname in bom["groups"].items():
        gr = [r for r in d["rows"] if r["group"] == g]
        if not gr:
            continue
        rows.append(f'<tr class="grp"><td colspan="6">{E(gname)}</td><td class="num">${fmt_money(d["totals"][g])}</td></tr>')
        for r in gr:
            t = thumb(r["sku"])
            im = f'<img src="{t}">' if t else ""
            have = sc == "B" and r["buy"] == 0
            b = '<span class="chip">есть в наборе</span>' if have else (f"{r['buy']} уп." if r["pack"] > 1 else f"{r['buy']}")
            note = f'<br><span class="muted" style="font-size:7pt">{E(r["note"])}</span>' if sc == "B" and r["note"] else ""
            rows.append(f'<tr class="{"have" if have else ""}"><td class="th">{im}</td><td>{E(name(r["sku"]))}{note}</td>'
                        f'<td><code>{E(r["sku"])}</code></td><td class="num">{r["need"]}</td><td class="num">{b}</td>'
                        f'<td class="num">{("$%.2f" % r["price"]) if r["price"] else ""}</td>'
                        f'<td class="num">{("$" + fmt_money(r["total"])) if r["total"] else ""}</td></tr>')
    title = "Что купить — всё с нуля" if sc == "A" else "Что купить — если есть набор goBILDA FTC Starter Kit 2026–27"
    sub = (f"Итого ${fmt_money(d['grand'])} (без пульта Driver Hub — ${fmt_money(d['grand'] - 275)})." if sc == "A" else
           f"Докупить на ${fmt_money(d['grand'])}. Набор 3200-4008-2627 стоит $899.99 (для команд FTC — $674.99).")
    return f'''<div class="page flow"><h2>{title}</h2><p class="muted" style="margin:0">{sub} Цены — goBILDA.com и revrobotics.com, ноябрь 2026.</p>
<table><thead><tr><th></th><th>Деталь</th><th>Артикул</th><th class="num">Нужно</th><th class="num">Купить</th><th class="num">Цена</th><th class="num">Сумма</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>'''


def build_print():
    facts = (f'<div class="facts"><div class="fact"><b>{W:.0f} × {L:.0f} × {H:.0f} мм</b><span>{W / 25.4:.1f} × {L / 25.4:.1f} × {H / 25.4:.1f}″ (лимит 18″)</span></div>'
             '<div class="fact"><b>6 / 8 моторов</b><span>2 / 8 серв</span></div><div class="fact"><b>Турель ±30°</b><span>венец 190 зуб. под шутером</span></div>'
             f'<div class="fact"><b>${fmt_money(bom["A"]["grand"])}</b><span>всё с нуля</span></div>'
             f'<div class="fact"><b>${fmt_money(bom["B"]["grand"])}</b><span>докупить к набору goBILDA</span></div>'
             f'<div class="fact"><b>≈{TOTAL_MIN / 60:.0f} ч</b><span>сборка, 23 шага</span></div></div>')
    cover = f'''<div class="page cover"><div><div class="muted" style="font-family:'JetBrains Mono';letter-spacing:.12em;font-size:8pt">FIRST TECH CHALLENGE · BIOBUZZ 2026–27</div>
<h1><span>ШМЕЛЬ</span></h1><h2 style="font-size:16pt;margin-top:2mm">Инструкция по сборке робота</h2>
<p style="max-width:150mm">Робот для улья HIVE из официальных деталей goBILDA и REV. Закрытая поворотная турель с зубчатым венцом под шутером. 23 шага от рамы до таблички номера. На каждом шаге есть детали с картинками и количеством, разнесённый вид и проверка.</p></div>
<img src="img/hero_turret.jpg" style="width:100%;border:1px solid #d4dae1;border-radius:3mm">{facts}</div>'''
    toc_items = [("Как он играет", ""), ("Соответствие правилам", ""), ("Что купить: с нуля", ""), ("Что купить: к набору goBILDA", ""),
                 ("Печать, резка, инструменты", "")] + [(f"Шаг {s['n']}. {s['title']}", "") for s in STEPS] + \
                [("Программа", ""), ("Чек-лист инспекции", "")]
    toc = '<div class="page"><h2>Содержание</h2><div class="toc">' + "".join(f"<div><span>{E(t)}</span></div>" for t, _ in toc_items) + \
          '</div><div class="grid2" style="margin-top:4mm"><div class="card"><h3>Как пользоваться</h3><ul class="tight">' \
          '<li>Перед шагом разложите детали из блока «Понадобится».</li><li>Синие пунктирные стрелки показывают, куда ставить деталь.</li>' \
          '<li>Детали прошлых шагов на рисунках светлее, новые — в цвете.</li><li>После шага пройдите «Проверку».</li></ul></div>' \
          '<div class="card"><h3>Как он играет</h3><p style="margin:1mm 0 0">TIP улья — 20 очков за мяч в поднятой ячейке HIVE. Интейк собирает до 4 POLLEN, ролик R1 поднимает их вертикально в турель. Закрытый флайвил стреляет назад-вверх под 60°, турель доворачивает на ±30° по AprilTag с камеры на турели.</p></div></div>' \
          '<img class="fig" src="img/hero_cut.jpg" style="max-height:88mm;margin-top:3mm"></div>'
    rules_p = f'''<div class="page"><h2>Соответствие правилам</h2><p class="muted" style="margin:0">Проверено скриптами на 3D-модели. Источник — FTC 2026–27 Competition Manual (BIOBUZZ), раздел 12.</p>
<table><thead><tr><th>Правило</th><th>Что проверяем</th><th class="num">У нас</th><th class="num">Лимит</th><th>Итог</th></tr></thead><tbody>{rules_rows()}</tbody></table>
<div class="grid2"><img src="img/view_side.jpg" style="width:100%;border:1px solid #d4dae1;border-radius:2mm"><img src="img/view_top.jpg" style="width:100%;border:1px solid #d4dae1;border-radius:2mm"></div></div>'''
    prep = f'''<div class="page"><h2>Печать, резка, инструменты</h2><div class="grid2">
<div class="card" style="grid-column:1/-1"><h3>3D-печать (PETG/ABS, 4 стенки, 40%)</h3><ul class="tight" style="display:block;columns:2;column-gap:6mm;font-size:8.6pt">{"".join(f"<li><b>{p['qty']}×</b> {E(p['name'])} — {E(p['why'])}<br><span class='muted' style='font-size:8pt'>{E(stl_line(p['id']))}</span></li>" for p in bom["printed"])}</ul><p class="muted" style="margin:1mm 0 0;font-size:8pt">Файлы STL — папка <code>cad/out/stl/</code>.</p></div>
<div class="card"><h3>Резка поликарбоната 1,5 мм</h3><ul class="tight"><li>1117-0216-0352 → широкая рампа 216 × 105 мм и капот 90 × 120 мм</li>
<li>1117-0040-0352 → 2 стенки воронки по 118 мм</li><li>Венец турели печатайте слоем 0,12 мм, соплом 0,4 — зубья MOD 0,8 мелкие</li>
<li>Надрежьте ножом 5–6 раз по ряду отверстий и отломите, кромки зачистите.</li></ul></div>
<div class="card"><h3>Инструменты</h3><ul class="tight"><li>Шестигранники 2,5 и 3 мм, ключ 7 мм</li><li>Дрель, ступенчатое сверло 4–20 мм, кернер, зенковка</li>
<li>Нож, лобзик, напильник, наждачка; фен — по желанию</li><li>Штангенциркуль, линейка, угольник, маркер</li><li>3D-принтер, защитные очки</li></ul></div>
<div class="card"><h3>Время</h3><p style="margin:1mm 0 0">Сборка ≈{TOTAL_MIN / 60:.0f} ч (23 шага) + печать ≈10 ч. Удобно разбить на 3 занятия: шаги 1–8, 9–15, 16–23.</p></div></div></div>'''
    code_p = f'<div class="page"><h2>Программа</h2>{CONTROLS}<p>Файл <code>code/ShmelTeleOp.java</code> скопируйте в <code>TeamCode/src/main/java/org/firstinspires/ftc/teamcode/</code>. Перед первым запуском поставьте робота на подставку и проверьте направления моторов.</p>{PORTS}</div>'
    cl = '<div class="page"><h2>Чек-лист инспекции</h2><ul class="cl">' + "".join(
        f'<li><div class="box"></div><span>{E(t)}</span><code>{r}</code></li>' for t, r in CHECKS) + '</ul>' \
        '<img class="fig" src="img/hero_rear.jpg" style="max-height:80mm;margin-top:3mm"></div>'
    pages = cover + toc + rules_p + p_buy("A") + p_buy("B") + prep + "".join(p_step(s) for s in STEPS) + code_p + cl
    pages = pages.replace(' loading="lazy"', "")   # в печати всё грузится сразу
    page = open(os.path.join(HERE, "print_template.html"), encoding="utf-8").read().replace("{{PAGES}}", pages)
    open(os.path.join(HERE, "print.html"), "w", encoding="utf-8").write(page)
    print("print.html", len(page) // 1024, "KB")


def copy_assets():
    make_drill_templates()
    shutil.copy(os.path.join(OUT, "instructions.json"), os.path.join(HERE, "instructions.json"))
    glb = open(os.path.join(OUT, "shmel_web.glb"), "rb").read()
    open(os.path.join(HERE, "shmel_web_glb.txt"), "w").write(base64.b64encode(glb).decode())
    for old in ("shmel_glb.txt", "drill_L.svg", "drill_R.svg"):
        p = os.path.join(HERE, old)
        if os.path.exists(p):
            os.remove(p)


def build_csv():
    """CSV для Excel (русская локаль): UTF-8 с BOM, разделитель «;», десятичная запятая."""
    import csv
    def num(v):
        return f"{v:.2f}".replace(".", ",") if isinstance(v, float) else v
    for sc in ("A", "B"):
        with open(os.path.join(HERE, f"shopping_{sc}.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Группа", "Деталь", "Артикул", "Нужно, шт", "Есть в наборе", "В упаковке", "Купить, уп.", "Цена $",
                        "Сумма $", "Где используется", "Примечание", "Ссылка"])
            for r in bom[sc]["rows"]:
                w.writerow([bom["groups"][r["group"]], name(r["sku"]), r["sku"], r["need"], r["from_kit"], r["pack"], r["buy"],
                            num(float(r["price"] or 0)), num(float(r["total"] or 0)), r["where"], r["note"], r["url"]])
            w.writerow([])
            w.writerow(["", "ИТОГО", "", "", "", "", "", "", num(float(bom[sc]["grand"]))])


def build_xlsx():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        print("openpyxl не установлен — XLSX пропущен")
        return
    wb = openpyxl.Workbook()
    for i, (sc, title) in enumerate((("A", "С нуля"), ("B", "К набору Starter Kit"))):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = title
        hdr = ["Группа", "Деталь", "Артикул", "Нужно, шт", "Есть в наборе", "В упаковке", "Купить", "Цена $", "Сумма $",
               "Где используется", "Примечание", "Ссылка"]
        ws.append(hdr)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="14181D")
        for r in bom[sc]["rows"]:
            ws.append([bom["groups"][r["group"]], name(r["sku"]), r["sku"], r["need"], r["from_kit"], r["pack"], r["buy"],
                       r["price"], r["total"], r["where"], r["note"], r["url"]])
            cell = ws.cell(row=ws.max_row, column=12)
            cell.hyperlink = r["url"]
            cell.style = "Hyperlink"
        ws.append([])
        ws.append(["", "ИТОГО", "", "", "", "", "", "", bom[sc]["grand"]])
        ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
        ws.cell(row=ws.max_row, column=9).font = Font(bold=True)
        for col, wdt in zip("ABCDEFGHIJKL", (22, 34, 18, 10, 12, 11, 9, 9, 10, 52, 48, 40)):
            ws.column_dimensions[col].width = wdt
        ws.freeze_panes = "A2"
    wb.save(os.path.join(HERE, "..", "SHMEL_Shopping_List.xlsx"))
    print("xlsx ok")


if __name__ == "__main__":
    copy_assets()
    build_web()
    build_print()
    build_csv()
    build_xlsx()
