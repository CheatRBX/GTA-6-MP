# ШМЕЛЬ — робот FTC BIOBUZZ 2026–27

Робот для улья HIVE с инструкцией по сборке от 0 до 100%. Модель собрана из официальных 3D-моделей деталей goBILDA и REV. Количество деталей и все размеры взяты из неё.

## С чего начать

| Файл | Что это |
|---|---|
| `SHMEL_Instruction_RU.pdf` | Инструкция для печати, A4: что купить, печать и резка, 22 шага сборки, проводка, программа, чек-лист инспекции |
| `SHMEL_Drill_Templates_A4.pdf` | Шаблоны сверловки боковых стенок 1:1. 2 листа A4, альбомная ориентация, печать в масштабе 100 % |
| `SHMEL_Shopping_List.xlsx` | Список покупок со ссылками на магазин. Два листа: «С нуля» и «К набору Starter Kit» |
| `manual/index.html` | То же в браузере, плюс 3D-модель с ползунком по шагам |
| `cad/out/shmel_detail_step.7z` | Полная сборка STEP: детали goBILDA/REV, имена, цвета. Открывается в Onshape, Fusion 360, SolidWorks. Распаковать: Windows 11 или 7-Zip (внутри 541 МБ) |
| `cad/out/stl/` | Печатные детали, список с количеством — `index.json` |
| `code/ShmelTeleOp.java` | TeleOp для FTC SDK |

## Коротко

- **Габарит:** 452 × 442 × 308 мм (17,8 × 17,4 × 12,1″). Лимит R102 — 18″. Раскладных узлов нет, поэтому R105 выполняется всегда.
- **Актуаторы:** 7 из 8 моторов и 1 из 8 серв (R503), все из разрешённых списков R501/R502.
- **Игра:** вмещает ровно 4 POLLEN (G407). Флайвил стреляет назад-вверх под 60° в поднятую ячейку HIVE (TIP — 20 очков).
- **Бюджет:** $2 840 «с нуля», включая пульт Driver Hub ($275). Если есть goBILDA FTC Starter Kit 2026–27 (3200-4008-2627, $899.99, для команд FTC — $674.99), докупить нужно на $2 400. Цены с goBILDA.com и revrobotics.com, ноябрь 2026.
- **Время:** сборка ≈10 ч (22 шага) + 3D-печать ≈6 ч.

## Как устроен CAD

| Путь | Что это |
|---|---|
| `cad/robot.py` | Параметры робота: положения валов, рампа, сверловка → `out/parts.json` |
| `cad/check_rules.py` | Проверка правил (R102, R105, R401, R501–R503, R601, R603, R701, G407) и пересечений → `out/rules.json` |
| `cad/vendor.py` | Скачивает официальные STEP goBILDA и REV и кэширует их в `cad/vendor/` (в git не попадает) |
| `cad/assembly.py`, `cad/geom.py` | Сборка из реальных деталей: 257 деталей, шаги, разнесение → `out/shmel_detail.glb`, `.step`, `instructions.json` |
| `cad/export_stl.py` | STL печатных деталей → `out/stl/` |
| `cad/optglb.sh` | Сжатие модели → `out/shmel_hq.glb` (для рендера), `out/shmel_web.glb` (для сайта) |
| `cad/bom2.py` | Список покупок по модели, два варианта → `out/bom2.json`, `bom2_A.csv`, `bom2_B.csv` |
| `cad/render2.html`, `render_jobs.py`, `render_all.js` | Картинки инструкции: разнесённые виды, выноски, миниатюры деталей → `manual/img/` |
| `cad/data/` | Русские названия деталей, состав Starter Kit, цены |
| `manual/steps.py` | Тексты 22 шагов |
| `manual/build2.py`, `make_pdf.js` | Генератор: `index.html`, `print.html`, PDF, XLSX, шаблоны сверловки |

## Как пересобрать

```bash
python3 -m venv .venv && .venv/bin/pip install cadquery openpyxl
cd ftc/shmel/cad
PY=../../../.venv/bin/python
$PY robot.py && $PY check_rules.py          # параметры и проверка правил
$PY assembly.py                             # сборка из STEP производителей (скачает их сама, первый раз — долго)
$PY export_stl.py                           # STL печатных деталей
./optglb.sh                                 # нужен Node.js
$PY bom2.py                                 # список покупок
python3 render_jobs.py && node render_all.js       # картинки (нужен Playwright с Chromium)
cd ../manual && $PY build2.py && node make_pdf.js  # сайт, PDF, XLSX
```

Номер команды на табличках задаётся переменной окружения `TEAM_NUMBER` (по умолчанию `12345`).

Печатные детали (уголки стенок, держатели, кронштейны, таблички) смоделированы в `assembly.py`, STL выгружает `export_stl.py`.

Полный STEP (`out/shmel_detail.step`, 541 МБ) в git не хранится. В репозитории лежит его архив `shmel_detail_step.7z`.
