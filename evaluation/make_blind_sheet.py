"""Prepare blind scoring for a run: rename outputs to random IDs and build a rating page.

    python -m evaluation.make_blind_sheet private/eval/runs/<run_id> --seed 7

Creates <run>/blind/ with:
  B001.png ...        outputs under random IDs (variant hidden, order shuffled)
  rating.html         open in a browser; shows person, garment and output for
                      each ID with score boxes, and exports ratings_<rater>.csv
  key.csv             blind_id -> pair_id, variant. Do NOT open before scoring.
Failed generations get no blind ID: they count as failures in the analysis.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import random
import shutil
from pathlib import Path

CRITERIA = [
    ("garment_color", "Garment colour matches"),
    ("garment_pattern_shape", "Pattern / print / shape matches"),
    ("person_consistency", "Same person (face, hair, body, pose)"),
    ("artifacts", "Free of artifacts (5 = none)"),
]


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)

    run_dir: Path = args.run_dir
    config = json.loads((run_dir / "run_config.json").read_text())
    manifest = Path(config["manifest"])
    with manifest.open(newline="", encoding="utf-8") as fh:
        pairs = {r["pair_id"]: r for r in csv.DictReader(fh)}
    with (run_dir / "results.csv").open(newline="", encoding="utf-8") as fh:
        done = [r for r in csv.DictReader(fh) if r["ok"] == "True" and r["output_file"]]

    blind = run_dir / "blind"
    if blind.exists():
        raise SystemExit(f"{blind} already exists; delete it to regenerate")
    blind.mkdir()
    rng = random.Random(args.seed)
    rng.shuffle(done)

    items = []
    with (blind / "key.csv").open("w", newline="", encoding="utf-8") as fh:
        key = csv.writer(fh)
        key.writerow(["blind_id", "pair_id", "variant"])
        for n, row in enumerate(done, 1):
            bid = f"B{n:03d}"
            src = run_dir / row["output_file"]
            dst = blind / f"{bid}{src.suffix}"
            shutil.copyfile(src, dst)
            key.writerow([bid, row["pair_id"], row["variant"]])
            pair = pairs[row["pair_id"]]
            rel = lambda f: os.path.relpath(manifest.parent / f, blind)
            items.append({"id": bid, "out": dst.name, "pair": row["pair_id"],
                          "person": rel(pair["person_file"]), "garment": rel(pair["garment_file"])})

    (blind / "rating.html").write_text(render(items), encoding="utf-8")
    print(f"{len(items)} outputs blinded in {blind}. Open rating.html to score.")
    return blind


def render(items: list[dict]) -> str:
    crit_js = json.dumps([c[0] for c in CRITERIA])
    rows = []
    for it in items:
        boxes = "".join(
            f'<label>{html.escape(label)}<select data-id="{it["id"]}" data-c="{key}">'
            '<option value=""></option>' + "".join(f"<option>{s}</option>" for s in range(1, 6)) + "</select></label>"
            for key, label in CRITERIA)
        rows.append(f"""
<section><h3>{it['id']} <small>pair {html.escape(it['pair'])}</small></h3>
<div class="imgs"><figure><img src="{html.escape(it['person'])}"><figcaption>person</figcaption></figure>
<figure><img src="{html.escape(it['garment'])}"><figcaption>garment</figcaption></figure>
<figure><img src="{html.escape(it['out'])}"><figcaption>output</figcaption></figure></div>
<div class="scores">{boxes}
<label>Usable as a shopping preview?<select data-id="{it['id']}" data-c="usable"><option value=""></option><option value="1">yes</option><option value="0">no</option></select></label>
<label class="wide">Notes<input data-id="{it['id']}" data-c="notes"></label></div></section>""")
    return f"""<!doctype html><meta charset="utf-8"><title>Blind rating</title>
<style>body{{font:14px system-ui;max-width:1100px;margin:20px auto;padding:0 16px}}
section{{border-top:1px solid #ddd;padding:12px 0}}.imgs{{display:flex;gap:10px}}figure{{margin:0;flex:1}}
img{{width:100%;height:340px;object-fit:contain;background:#f4f4f4}}figcaption{{text-align:center;color:#777}}
.scores{{display:flex;flex-wrap:wrap;gap:12px;margin-top:8px}}label{{display:flex;flex-direction:column;font-size:12px}}
.wide{{flex:1}}header{{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd}}</style>
<header><b>Blind rating</b> — score each output 1–5 using docs/rubric.md. Rater ID: <input id="rater" size="8" placeholder="R1">
<button onclick="save()">Export CSV</button> <span id="count"></span></header>
{''.join(rows)}
<script>
const C={crit_js}.concat(['usable','notes']);
const KEY='blind-ratings-'+location.pathname;
function load(){{try{{const d=JSON.parse(localStorage.getItem(KEY)||'{{}}');document.querySelectorAll('[data-id]').forEach(e=>{{const v=(d[e.dataset.id]||{{}})[e.dataset.c];if(v!==undefined)e.value=v;}});}}catch(e){{}}count();}}
function collect(){{const d={{}};document.querySelectorAll('[data-id]').forEach(e=>{{(d[e.dataset.id]=d[e.dataset.id]||{{}})[e.dataset.c]=e.value;}});return d;}}
function count(){{const d=collect();const n=Object.values(d).filter(r=>{crit_js}.every(c=>r[c])).length;document.getElementById('count').textContent=n+' / '+Object.keys(d).length+' complete';}}
document.addEventListener('change',()=>{{try{{localStorage.setItem(KEY,JSON.stringify(collect()))}}catch(e){{}}count();}});
function save(){{const r=document.getElementById('rater').value.trim();if(!r){{alert('Enter a rater ID first');return;}}
const d=collect();let csv='blind_id,rater,'+C.join(',')+'\\n';
for(const [id,row] of Object.entries(d)){{csv+=[id,r].concat(C.map(c=>'"'+String(row[c]||'').replace(/"/g,'""')+'"')).join(',')+'\\n';}}
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{{type:'text/csv'}}));a.download='ratings_'+r+'.csv';a.click();}}
load();
</script>"""


if __name__ == "__main__":
    main()
