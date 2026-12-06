"""v2 stage-1 round-2 hard-source sampling (2026-12-06, prepared, submitted only after the gold branch decision).
Usage: hard_sample_runner.py ADAPTER_DIR SHARD NSHARDS. Samples N=16 (temp .7, top_p .9, top_k 0, max_new 2048,
max_time 300 s per call) for the Hard / >20-node training-split sources in hard_sources_selected.json, shard SHARD of
NSHARDS, same RSI prompt and template as every round. Greedy 1 + 16 samples per source, written to
hard_out/raw/{i:04d}.json with per-draft EOS flag; resumable (existing files are skipped). No training/API."""
import json
import os
from pathlib import Path
import sys
import time

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
N, TEMP, TOP_P, MAX_NEW, CALL_SECONDS, SEED = 16, 0.7, 0.9, 2048, 300, 20261206


def main(adapter, shard, nshards):
    here = Path(__file__).resolve().parent
    rows = json.loads((here / 'hard_sources_selected.json').read_text())
    out = here / 'hard_out' / 'raw'; out.mkdir(parents=True, exist_ok=True)
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True); tok.padding_side = 'left'
    model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16, attn_implementation='sdpa').to('cuda')
    model = PeftModel.from_pretrained(model, adapter).merge_and_unload(); model.eval()
    eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
    pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
    for i, r in enumerate(rows):
        if i % nshards != shard or (out / f'{i:04d}.json').exists():
            continue
        t0 = time.monotonic()
        p = tok.apply_chat_template([{'role': 'user', 'content': PREFIX + r['description']}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        enc = tok([p], return_tensors='pt').to('cuda'); drafts = []
        for kind, nret, opts in (('greedy', 1, dict(do_sample=False)), ('sample', N, dict(do_sample=True, temperature=TEMP, top_p=TOP_P, top_k=0))):
            torch.manual_seed(SEED + i); torch.cuda.manual_seed_all(SEED + i)
            with torch.inference_mode():
                res = model.generate(**enc, num_return_sequences=nret, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS, pad_token_id=pad, **opts)
            for seq in res[:, enc['input_ids'].shape[1]:].tolist():
                cut = next((j for j, x in enumerate(seq) if x in eos), None)
                seq = seq[:cut + 1] if cut is not None else [x for x in seq if x != pad]
                drafts.append(dict(kind=kind, completion=tok.decode(seq, skip_special_tokens=True), tokens=len(seq), eos_complete=cut is not None))
        (out / f'{i:04d}.json').write_text(json.dumps(dict(index=i, id=r['id'], drafts=drafts, seconds=time.monotonic() - t0,
                                                         job=os.environ.get('SLURM_JOB_ID')), ensure_ascii=False))
        print(json.dumps(dict(i=i, seconds=round(time.monotonic() - t0, 1))), flush=True)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
