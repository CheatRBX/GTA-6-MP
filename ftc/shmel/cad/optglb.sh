#!/bin/bash
# Сжатие 3D-модели после assembly.py:
#   out/shmel_detail.glb -> out/shmel_hq.glb  (для render_all.js)
#                        -> out/shmel_web.glb (для 3D-просмотра в мануале)
# Нужен Node.js; npx сам скачает @gltf-transform/cli.
set -e
cd "$(dirname "$0")/out"
GT="npx --yes @gltf-transform/cli@4.1.1"
$GT weld shmel_detail.glb _w.glb
$GT simplify _w.glb _hq.glb --ratio 0.4 --error 0.0002
$GT meshopt _hq.glb shmel_hq.glb --level medium
$GT simplify _w.glb _web.glb --ratio 0.1 --error 0.0015
$GT meshopt _web.glb shmel_web.glb --level high
rm -f _w.glb _hq.glb _web.glb
ls -la shmel_hq.glb shmel_web.glb
