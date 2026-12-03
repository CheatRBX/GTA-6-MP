#!/usr/bin/env python3
"""Список кадров инструкции -> out/render_jobs.json (рендерит render_all.js через Playwright)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WH = "w=1400&h=1000"

STEP_SHOTS = {
    1: [("a", "az=35&el=30")],
    2: [("a", "az=35&el=34")],
    3: [("a", "az=35&el=-30&ground=0")],
    4: [("a", "az=35&el=24")],
    5: [("a", "mode=solo&solo=^side_plate_R$&az=0&el=0&labels=0&fov=14"),
        ("b", "mode=solo&solo=^side_plate_L$&az=180&el=0&labels=0&fov=14")],
    6: [("a", "az=40&el=32")],
    7: [("a", "az=22&el=16&zoom=1.05")],
    8: [("a", "az=40&el=36")],
    9: [("a", "az=70&el=42&hide=side_plate_R")],
    10: [("a", "az=55&el=22&zoom=1.7&target=0,80,110&hide=side_plate_R")],
    11: [("a", "az=40&el=28&zoom=1.6&target=0,110,120&hide=side_plate_R")],
    12: [("a", "az=78&el=26")],
    13: [("a", "az=-15&el=16"), ("b", "az=195&el=16")],
    14: [("a", "az=45&el=42&zoom=1.6&target=0,60,165&hide=side_plate_R|top_")],
    15: [("a", "az=40&el=38&zoom=1.9&target=0,64,172&hide=side_plate_R|top_")],
    16: [("a", "az=30&el=26&zoom=1.5&target=0,30,220&hide=side_plate_R|top_")],
    17: [("a", "az=-35&el=22&zoom=1.5&target=0,60,230&hide=side_plate_R|top_")],
    18: [("a", "az=55&el=18&zoom=1.7&target=0,70,215&hide=side_plate_R|top_|turret_cheek_L"),
         ("b", "az=8&el=10&zoom=1.9&target=0,50,215&hide=side_plate_R|top_|turret_cheek_R|belt_flywheel|pulley_FW|pulley_motor_FW|^gate_servo$")],
    19: [("a", "az=-140&el=30&zoom=1.5&target=0,-10,250&hide=side_plate_L|top_")],
    20: [("a", "az=200&el=20"), ("b", "az=-35&el=22")],
    21: [("a", "az=-35&el=22"), ("b", "az=212&el=22")],
    23: [("a", "az=40&el=28")],
}

HERO = {
    "hero_iso": "mode=final&az=38&el=24&labels=0",
    "hero_turret": "mode=final&az=-150&el=48&zoom=1.55&target=0,10,215&labels=0",
    "hero_rear": "mode=final&az=-135&el=26&labels=0",
    "hero_cut": "mode=final&clip=0&az=0&el=6&labels=0&fov=16",
    "view_side": "mode=final&az=0&el=0&labels=0&fov=8",
    "view_top": "mode=final&az=0&el=89.5&labels=0&fov=8",
    "view_front": "mode=final&az=90&el=0&labels=0&fov=8",
    "view_rear": "mode=final&az=-90&el=0&labels=0&fov=8",
}

THUMBS = {
    "3209-0001-0007": "^strafer_", "5203-2402-0019": "^strafer_motor_RF$", "3625-0202-0104": "^strafer_wheel_RF$",
    "1120-0017-0432": "^strafer_rail_L$", "1120-0010-0264": "^strafer_crossbeam_center$",
    "2110-0608-0002": "^strafer_hubshaft_RF$",
    "1116-0232-0424": "^side_plate_R$", "PRINT-PLATE-BRACKET": "^bracket_R_mid$", "1611-0514-4008": "^bearing_R_FR$",
    "1516-4008-2640": "^standoff_top_front$", "2800-0004-0008": "^scr_so_top_front_1$",
    "2800-0004-0010": "^scr_br_R_mid_0_88$", "2800-0004-0030": "^scr_gecko72_FR_0_0$",
    "2812-0004-0007": "^nut_br_R_mid_0_88$", "1117-0216-0352": "^ramp_wide$", "1117-0040-0352": "^funnel_wall_R$",
    "PRINT-LIP-HANGER": "^lip_hanger_R$", "PRINT-CHUTE": "^chute$", "PRINT-HOOD-RIB": "^hood_rib_L$",
    "2106-4008-3120": "^shaft_R1$", "3613-4008-0048": "^gecko48_R1_0$", "2923-1024-4008": "^collar_R1_0$",
    "3422-4008-0020": "^pulley_R1_R$", "3423-0006-0184": "^belt_R1_FR$", "3423-0006-0360": "^belt_motor_R1$",
    "3423-0006-0312": "^belt_flywheel$", "3632-0014-0072": "^gecko72_FR_0$", "1309-0016-4008": "^gecko72_FR_0_hub$",
    "5203-2402-0014": "^motor_intake$", "3613-0014-0096": "^gecko96_0$", "5203-2402-0001": "^motor_flywheel$",
    "2000-0025-0003": "^gate_servo$", "1906-0025-0032": "^gate_servohub$", "PRINT-GATE-FINGER": "^gate_finger$",
    "PRINT-TURRET-DECK": "^turret_deck$", "PRINT-DECK-BRACKET": "^deck_bracket_R_144$",
    "1600-0001-0120": "^turret_bearing$", "2305-0025-0048": "^turret_pinion$",
    "PRINT-TURRET-GEAR": "^turret_base$", "PRINT-TURRET-CLAMP": "^turret_clamp_0$",
    "1116-0088-0232": "^turret_cheek_R$", "PRINT-CHEEK-BRACKET": "^cheek_bracket_R$", "2106-4008-1440": "^shaft_FW$",
    "PRINT-ROOF": "^turret_roof$", "1209-0001-0001": "^battery_mount$", "3100-0012-0020": "^battery$",
    "3103-0005-0001": "^power_switch$", "REV-31-1595": "^control_hub$", "REV-31-1153": "^expansion_hub$",
    "3122-0002-0001": "^limelight$", "PRINT-LL-MOUNT": "^ll_mount$", "REV-31-1557": "^color_sensor$",
    "PRINT-SIGN": "^sign_R(_number)?$", "1501-0006-0240": "^sign_R_standoff0$", "POLLEN": "^pollen_1$",
    "REV-31-1596": "^driver_hub$",
}


def main():
    jobs = []
    for st, shots in STEP_SHOTS.items():
        for suf, qs in shots:
            jobs.append(dict(out=f"step{st:02d}{suf}.jpg", q=f"step={st}&{qs}&{WH}"))
    for name, qs in HERO.items():
        jobs.append(dict(out=f"{name}.jpg", q=f"step=99&{qs}&{WH}"))
    for sku, rx in THUMBS.items():
        jobs.append(dict(out=f"thumb_{sku}.png",
                         q=f"mode=solo&solo={rx}&step=99&bg=transparent&labels=0&az=35&el=25&fov=18&w=360&h=280&pr=2"))
    json.dump(jobs, open(os.path.join(HERE, "out", "render_jobs.json"), "w"), ensure_ascii=False, indent=0)
    print(len(jobs), "кадров")


if __name__ == "__main__":
    main()
