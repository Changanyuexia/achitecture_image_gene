"""Resume greedy holdout generation (2026-12-06) for arms whose original job timed out, and the gold-full-SFT arm.
Identical decoding to holdout_greedy_runner.py (same prompt, template, greedy, max_new 2048, max_time 300 s per batch
of 8, same batch boundaries, so left-padding is identical). A batch is regenerated only if any of its items is missing,
and only missing files are written; existing outputs are never overwritten.
Usage: resume_greedy_runner.py INPUTS_JSON OUT_ROOT NAME=ADAPTER_DIR|base [NAME=...]"""
import json
import os
from pathlib import Path
import sys
import time

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
B, MAX_NEW, CALL_SECONDS = 8, 2048, 300


def main(inputs, out_root, specs):
    rows = json.loads(Path(inputs).read_text())
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True); tok.padding_side = 'left'
    for spec in specs:
        name, adapter = spec.split('=', 1)
        out = Path(out_root) / name; out.mkdir(parents=True, exist_ok=True)
        todo = [s for s in range(0, len(rows), B) if any(not (out / f'{k:03d}.json').exists() for k in range(s, min(s + B, len(rows))))]
        print(json.dumps(dict(name=name, batches_todo=len(todo))), flush=True)
        if not todo:
            continue
        t0 = time.monotonic(); written = 0
        model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16,
                                                     attn_implementation='sdpa').to('cuda')
        if adapter != 'base':
            model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
        model.eval()
        eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
        pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
        for s in todo:
            batch = list(enumerate(rows))[s:s + B]
            prompts = [tok.apply_chat_template([{'role': 'user', 'content': PREFIX + r['description']}], tokenize=False,
                                               add_generation_prompt=True, enable_thinking=False) for _, r in batch]
            enc = tok(prompts, return_tensors='pt', padding=True).to('cuda')
            with torch.inference_mode():
                res = model.generate(**enc, do_sample=False, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS, pad_token_id=pad)
            for (k, r), seq in zip(batch, res[:, enc['input_ids'].shape[1]:].tolist()):
                p = out / f'{k:03d}.json'
                if p.exists():
                    continue
                cut = next((i for i, x in enumerate(seq) if x in eos), None)
                seq = seq[:cut + 1] if cut is not None else [x for x in seq if x != pad]
                p.write_text(json.dumps(dict(index=k, id=r['id'], completion=tok.decode(seq, skip_special_tokens=True),
                                             tokens=len(seq), eos_complete=cut is not None, resumed=True), ensure_ascii=False))
                written += 1
        (out / f'resume_summary_{os.environ.get("SLURM_JOB_ID")}.json').write_text(json.dumps(dict(adapter=adapter, written=written, seconds=time.monotonic() - t0)))
        print(json.dumps(dict(name=name, written=written, seconds=round(time.monotonic() - t0))), flush=True)
        del model; torch.cuda.empty_cache()


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
