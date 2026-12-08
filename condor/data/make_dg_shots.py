"""M1 natural-mode inputs for DiagramGen dot44 (2026-12-08): Text2Arch convention card + TF-IDF top-3 Text2Arch training
shots (same pool/exclusions/shot format as build_data.py; pool = gfull train_sft minus holdout500 papers/descriptions).
Output fs_dg44_card.json rows: id, k, description(=expanded_query), card, shots, shot_sources."""
import json, os
from pathlib import Path
import build_data as BD
from add_cards import CARDS
H = Path(__file__).resolve().parent; S = Path(os.environ.get("PM_ROOT", H.parent))
t2a = json.loads((S / "primmorph_goldsft_full_20261206_v1/train_sft.json").read_text())
hold = [r for p in ("primmorph_rsi_holdout100_20261206_v1/inputs.json", "primmorph_rsi_holdout_ext400_20261206_v1/inputs.json") for r in json.loads((S / p).read_text())]
hp, hd = {BD.paper(r["id"]) for r in hold}, {r["description"].strip() for r in hold}
pool = [t for t in t2a if BD.paper(t["source"]) not in hp and t["description"].strip() not in hd]
rows = [r for r in json.loads((H / "inputs.json").read_text()) if r["lang"] == "dot"]
sh = BD.shots_for([r["expanded_query"] for r in rows], pool, False)
out = [dict(id=r["id"], k=int(r["k"]), description=r["expanded_query"], card=CARDS["t2a"], shots=s, shot_sources=src) for r, (s, src) in zip(rows, sh)]
(H / "fs_dg44_card.json").write_text(json.dumps(out, ensure_ascii=False))
print(len(out), len(pool))
