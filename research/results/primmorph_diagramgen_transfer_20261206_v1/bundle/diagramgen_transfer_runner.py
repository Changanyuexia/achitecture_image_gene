"""DiagramGen test-only zero-shot transfer generation (2026-12-06). Usage: diagramgen_transfer_runner.py NAME=ADAPTER|base
Two prompt modes per arm, both greedy (max_new 2048, max_time 300 s per batch of 16, Qwen3 chat template, thinking off):
  dot44     : the 44 items with a DOT reference, prompt = RSI DOT PREFIX + expanded_query (same as all RSI/holdout runs)
  native270 : all 270 items, prompt = expanded_query alone (names its own target language)
Writes out/<NAME>/<mode>/{k:03d}.json; never overwrites an existing item file (resumable). No training/API."""
import json
import os
from pathlib import Path
import sys
import time

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
B, MAX_NEW, CALL_SECONDS = 16, 2048, 300


def prompt(mode, r):
    return PREFIX + r['expanded_query'] if mode == 'dot44' else r['expanded_query']


def main(specs):
    here = Path(__file__).resolve().parent
    rows = json.loads((here / 'inputs.json').read_text())
    jobs = {'dot44': [r for r in rows if r['lang'] == 'dot'], 'native270': rows}
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True); tok.padding_side = 'left'
    for spec in specs:
        name, adapter = spec.split('=', 1)
        t0 = time.monotonic()
        model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16,
                                                     attn_implementation='sdpa').to('cuda')
        if adapter != 'base':
            model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
        model.eval()
        eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
        pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
        for mode, items in jobs.items():
            out = here / 'out' / name / mode; out.mkdir(parents=True, exist_ok=True)
            for s in range(0, len(items), B):
                batch = [r for r in items[s:s + B] if not (out / f"{r['k']:03d}.json").exists()]
                if not batch:
                    continue
                ps = [tok.apply_chat_template([{'role': 'user', 'content': prompt(mode, r)}], tokenize=False,
                                              add_generation_prompt=True, enable_thinking=False) for r in batch]
                enc = tok(ps, return_tensors='pt', padding=True).to('cuda')
                with torch.inference_mode():
                    res = model.generate(**enc, do_sample=False, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS, pad_token_id=pad)
                for r, seq in zip(batch, res[:, enc['input_ids'].shape[1]:].tolist()):
                    cut = next((i for i, x in enumerate(seq) if x in eos), None)
                    seq = seq[:cut + 1] if cut is not None else [x for x in seq if x != pad]
                    (out / f"{r['k']:03d}.json").write_text(json.dumps(dict(k=r['k'], id=r['id'], mode=mode, completion=tok.decode(seq, skip_special_tokens=True),
                                                                          tokens=len(seq), eos_complete=cut is not None), ensure_ascii=False))
            print(json.dumps(dict(name=name, mode=mode, seconds=round(time.monotonic() - t0))), flush=True)
        (here / 'out' / name / f'summary_{os.environ.get("SLURM_JOB_ID")}.json').write_text(json.dumps(dict(adapter=adapter, seconds=time.monotonic() - t0)))
        del model; torch.cuda.empty_cache()


if __name__ == '__main__':
    main(sys.argv[1:])
