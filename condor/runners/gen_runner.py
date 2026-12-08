"""Greedy generation for the convention round (2026-12-07). Decoding identical to resume_greedy_runner.py /
fewshot_runner.py (greedy, max_new 2048, max_time 300 s per batch of 8, non-thinking chat template); prompt =
zero-shot PREFIX+description, or the retrieval few-shot prompt when the input row has 'shots' (identical strings).
Sharding: only batches with (start // 8) % NSHARD == SHARD; outputs keep the global index; never overwritten.
Usage: gen_runner.py INPUTS_JSON OUT_DIR ADAPTER[@ALPHA]|base SHARD NSHARD
v2 (2026-12-08, multi-base): model from PM_MODEL (see sft_runner.py); PM_DEVICE_MAP=auto spreads large models over the
allocated GPUs; no second BOS. Defaults identical to v1."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sft_runner import SNAPSHOT, user_text, chat, add_specials, load_tokenizer  # noqa: E402

B, MAX_NEW, CALL_SECONDS = 8, 2048, 300


def main(inputs, out, adapter, shard, nshard):
    shard, nshard = int(shard), int(nshard); rows = json.loads(Path(inputs).read_text())
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    todo = [s for s in range(0, len(rows), B) if (s // B) % nshard == shard
            and any(not (out / f'{k:03d}.json').exists() for k in range(s, min(s + B, len(rows))))]
    print(json.dumps(dict(batches_todo=len(todo))), flush=True)
    if not todo:
        return
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import PeftModel
    tok = load_tokenizer(); tok.padding_side = 'left'
    if os.environ.get('PM_DEVICE_MAP'):
        model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16, attn_implementation='sdpa',
                                                     device_map=os.environ['PM_DEVICE_MAP'])
    else:
        model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16, attn_implementation='sdpa').to('cuda')
    if adapter != 'base':  # ADAPTER[@ALPHA]: ALPHA scales the LoRA delta (weight interpolation base + ALPHA * (ft - base))
        path, _, alpha = adapter.partition('@')
        model = PeftModel.from_pretrained(model, path)
        if alpha:
            n = 0
            for m in model.modules():
                if hasattr(m, 'scaling') and isinstance(m.scaling, dict):
                    for k in m.scaling:
                        m.scaling[k] *= float(alpha); n += 1
            print(json.dumps(dict(alpha=float(alpha), scaled_modules=n)), flush=True)
            assert n > 0
        model = model.merge_and_unload()
    model.eval(); t0 = time.monotonic(); written = 0
    eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
    pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
    for s in todo:
        batch = list(enumerate(rows))[s:s + B]
        prompts = [chat(tok, user_text(r)) for _, r in batch]
        enc = tok(prompts, return_tensors='pt', padding=True, add_special_tokens=add_specials(tok, prompts[0])).to('cuda')
        with torch.inference_mode():
            res = model.generate(**enc, do_sample=False, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS, pad_token_id=pad)
        for (k, r), seq in zip(batch, res[:, enc['input_ids'].shape[1]:].tolist()):
            p = out / f'{k:03d}.json'
            if p.exists():
                continue
            cut = next((i for i, x in enumerate(seq) if x in eos), None)
            seq = seq[:cut + 1] if cut is not None else [x for x in seq if x != pad]
            p.write_text(json.dumps(dict(index=k, id=r['id'], completion=tok.decode(seq, skip_special_tokens=True), tokens=len(seq),
                                         eos_complete=cut is not None), ensure_ascii=False))
            written += 1
        print(json.dumps(dict(start=s, seconds=round(time.monotonic() - t0))), flush=True)
    (out / f'summary_{os.environ.get("SLURM_JOB_ID")}.json').write_text(json.dumps(dict(adapter=adapter, model=SNAPSHOT, written=written, seconds=time.monotonic() - t0)))


if __name__ == '__main__':
    main(*sys.argv[1:])
