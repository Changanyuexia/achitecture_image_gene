"""Anti-repetition decoding check (2026-12-06), dev40 first 20 items (exposed development set, NOT holdout).
Usage: decode_guard_runner.py NAME=ADAPTER|base. For each config, greedy, max_new 2048, max_time 300 s per batch of 8,
same prompt/template as RSI. Configs: plain, rp1.05, rp1.10 (repetition_penalty), nrng24 (no_repeat_ngram_size 24).
Writes out/<NAME>/<config>/{k:03d}.json. No training/API."""
import json
from pathlib import Path
import sys
import time

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
B, MAX_NEW, CALL_SECONDS = 8, 2048, 300
CONFIGS = {'plain': {}, 'rp1.05': dict(repetition_penalty=1.05), 'rp1.10': dict(repetition_penalty=1.10),
           'nrng24': dict(no_repeat_ngram_size=24)}


def main(specs):
    here = Path(__file__).resolve().parent
    rows = json.loads((here / 'inputs.json').read_text())
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True); tok.padding_side = 'left'
    for spec in specs:
        name, adapter = spec.split('=', 1)
        model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16,
                                                     attn_implementation='sdpa').to('cuda')
        if adapter != 'base':
            model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
        model.eval()
        eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
        pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
        for cfg, kw in CONFIGS.items():
            out = here / 'out' / name / cfg; out.mkdir(parents=True, exist_ok=True); t0 = time.monotonic()
            for s in range(0, len(rows), B):
                batch = [(k, r) for k, r in list(enumerate(rows))[s:s + B] if not (out / f'{k:03d}.json').exists()]
                if not batch:
                    continue
                ps = [tok.apply_chat_template([{'role': 'user', 'content': PREFIX + r['description']}], tokenize=False,
                                              add_generation_prompt=True, enable_thinking=False) for _, r in batch]
                enc = tok(ps, return_tensors='pt', padding=True).to('cuda')
                with torch.inference_mode():
                    res = model.generate(**enc, do_sample=False, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS, pad_token_id=pad, **kw)
                for (k, r), seq in zip(batch, res[:, enc['input_ids'].shape[1]:].tolist()):
                    cut = next((i for i, x in enumerate(seq) if x in eos), None)
                    seq = seq[:cut + 1] if cut is not None else [x for x in seq if x != pad]
                    (out / f'{k:03d}.json').write_text(json.dumps(dict(index=k, id=r['id'], config=cfg, completion=tok.decode(seq, skip_special_tokens=True),
                                                                        tokens=len(seq), eos_complete=cut is not None), ensure_ascii=False))
            print(json.dumps(dict(name=name, config=cfg, seconds=round(time.monotonic() - t0))), flush=True)
        del model; torch.cuda.empty_cache()


if __name__ == '__main__':
    main(sys.argv[1:])
