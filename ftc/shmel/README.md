# ШМЕЛЬ — робот FTC BIOBUZZ 2026–27

Параметрический CAD (CadQuery) и полная инструкция сборки из реальных деталей goBILDA и REV.

- **Габарит:** 454 × 444 × 308 мм (17,9 × 17,5 × 12,1″), лимит R102 — 18″. Раскладных узлов нет, так что R105 выполняется всегда.
- **Актуаторы:** 7 из 8 моторов и 1 из 8 серв (R503), все из разрешённых списков.
- **Игра:** вмещает ровно 4 POLLEN (G407). Флайвил стреляет назад-вверх под 60° в HIVE (TIP — 20 очков).
- **Бюджет:** ≈ $2 837 с пультом Driver Hub. Цены — goBILDA/REV, ноябрь 2026.

Мануал (HTML): `manual/index.html`. В нём 3D-модель с ползунком по шагам, BOM, сверловка, сборка 0→100%, проводка, код, чек-лист инспекции.

## Файлы

| Путь | Что это |
|---|---|
| `cad/robot.py` | Исходник CAD: все размеры и положения валов — параметры в начале файла |
| `cad/check_rules.py` | Проверка по правилам (R102, R105, R401, R501–R503, R601, R603, R701, G407) и поиск пересечений деталей |
| `cad/bom.py` | Спецификация с артикулами и ценами → `cad/out/bom.csv`, `bom.json` |
| `cad/make_assets.py` | Шаблоны сверловки 1:1 (SVG), STL печатных деталей |
| `cad/render.html` | Рендер видов для мануала (three.js) |
| `cad/out/shmel.step` | Сборка STEP с именами и цветами — для Onshape / Fusion 360 / SolidWorks |
| `cad/out/shmel.glb` | Лёгкая 3D-модель |
| `cad/out/stl/` | Печатные детали |
| `cad/data/gobilda_catalog.json` | Снимок каталога goBILDA (артикулы, названия, цены) |
| `code/ShmelTeleOp.java` | TeleOp для FTC SDK |
| `manual/` | Мануал и генератор `build_manual.py` |

## Как пересобрать

```bash
python3 -m venv .venv && .venv/bin/pip install cadquery
cd ftc/shmel/cad
../../../.venv/bin/python robot.py         # STEP, GLB, parts.json
../../../.venv/bin/python check_rules.py   # проверка правил → out/rules.json (код выхода 1 при нарушении)
python3 bom.py                             # спецификация
../../../.venv/bin/python make_assets.py   # шаблоны сверловки и STL
cd ../manual && python3 build_manual.py    # manual/index.html
```

Номер команды на табличках задаётся переменной окружения `TEAM_NUMBER` (по умолчанию `12345`).

Размеры покупных деталей сняты с официальных STEP-файлов goBILDA. В модели детали упрощены: габариты, посадки и положения совпадают с оригиналом, а мелкие детали формы опущены.
