"""Read-only: re-reads data/staging/model_experiments/river_link.json and shows the river decision under both
readings of its rule, with unrounded differences. Writes nothing.

    python scripts/river_rule_check.py

Reading 1 (as coded in river_link.py): the river trigger's OWN precision >= the tiers' precision, recall +1 pt,
false alarms +0.5 per district-year at most.
Reading 2 (stricter): the COMBINED tiers + river precision must not fall below the tiers' precision.
The live API adds the river arm to Detector D only if the verdict is use_in_D AND LW_RIVER_IN_D=1 is set.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
p = ROOT / "data" / "staging" / "model_experiments" / "river_link.json"
if not p.exists():
    sys.exit(f"missing {p}")
r = json.loads(p.read_text())
print("stored verdict:", r.get("verdict"), "| coverage:", r.get("coverage"))
for per, x in r.get("trigger", {}).items():
    al, ti, tr = x["river_alone"], x["tiers"], x["tiers_plus_river"]
    d_rec = tr["recall"] - ti["recall"]
    d_fa = tr["false_alarms_per_area_year"] - ti["false_alarms_per_area_year"]
    r1 = al["precision"] >= ti["precision"] and d_rec >= 0.01 and d_fa <= 0.5 + 1e-9
    r2 = tr["precision"] >= ti["precision"] and d_rec >= 0.01 and d_fa <= 0.5 + 1e-9
    print(f"\n{per}: river alone recall {al['recall']:.3f}, precision {al['precision']:.3f}, FA/area-yr {al['false_alarms_per_area_year']}")
    print(f"  tiers {ti['recall']:.3f}/{ti['precision']:.3f}/{ti['false_alarms_per_area_year']}  ->  tiers+river {tr['recall']:.3f}/{tr['precision']:.3f}/{tr['false_alarms_per_area_year']}")
    print(f"  recall change {d_rec * 100:+.1f} pts, combined precision change {(tr['precision'] - ti['precision']) * 100:+.1f} pts, false alarms {d_fa:+.2f}")
    print(f"  surge rate when river high {x.get('surge_rate_when_high')} vs otherwise {x.get('surge_rate_otherwise')}")
    print(f"  reading 1 (as coded): {'PASS' if r1 else 'FAIL'}   reading 2 (combined precision): {'PASS' if r2 else 'FAIL'}")
if "ablation" in r:
    ab = r["ablation"]
    print(f"\nablation (model input, reported only): MAE {ab['mae_without']} -> {ab['mae_with']}, gain {ab['mae_gain']}, {ab['verdict']}")
