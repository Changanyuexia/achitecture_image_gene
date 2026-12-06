"""ReST-EM / expert-iteration round (2026-12-05): LoRA SFT of Qwen3-8B on its own best training-split samples
(selected by official Edge F1 against the training reference, threshold fixed in the builder), then dev40 evaluation
with the SAME protocol as the baseline pool: 1 greedy + N=8 samples (temp .7, top_p .9, top_k 0), non-thinking chat
template, baseline instruction prefix, teacher-forced log-prob under the fine-tuned model. No API."""
import argparse
import json
import os
from pathlib import Path
import random
import time

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
EPOCHS, LR, ACCUM, MAXLEN, RANK, SEED = 2, 1e-4, 8, 3072, 16, 20261205
N, B, TEMP, TOP_P, MAX_NEW, CALL_SECONDS = 8, 4, 0.7, 0.9, 2048, 300


def main(args):
    began = time.monotonic()
    here = Path(__file__).resolve().parent
    out = here / args.out; (out / 'raw').mkdir(parents=True, exist_ok=False)
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(SEED); random.seed(SEED)
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16,
                                                 attn_implementation='sdpa').to('cuda')
    eos = model.generation_config.eos_token_id; eos = eos if isinstance(eos, list) else [eos]
    im_end = tok.convert_tokens_to_ids('<|im_end|>')
    chat = lambda d: tok.apply_chat_template([{'role': 'user', 'content': PREFIX + d}], tokenize=False,  # noqa: E731
                                             add_generation_prompt=True, enable_thinking=False)
    data = json.loads((here / args.train).read_text())
    ex = []
    for r in data:
        p = tok(chat(r['description']))['input_ids']; t = tok(r['target'], add_special_tokens=False)['input_ids'] + [im_end]
        ids = (p + t)[:MAXLEN]; lab = ([-100] * len(p) + t)[:MAXLEN]
        ex.append((ids, lab))
    model.gradient_checkpointing_enable(); model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=RANK, lora_alpha=2 * RANK, lora_dropout=0.05, task_type='CAUSAL_LM',
                                             target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=0.0)
    total = EPOCHS * len(ex) // ACCUM; step = 0; log = []
    model.train()
    for ep in range(EPOCHS):
        random.shuffle(ex)
        for j, (ids, lab) in enumerate(ex):
            x = torch.tensor([ids], device='cuda'); y = torch.tensor([lab], device='cuda')
            with torch.autocast('cuda', dtype=torch.bfloat16):
                loss = model(input_ids=x, labels=y).loss
            (loss / ACCUM).backward()
            if (j + 1) % ACCUM == 0:
                for g in opt.param_groups:
                    g['lr'] = LR * min(1.0, (step + 1) / 5) * max(0.1, 1 - step / max(1, total))
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); opt.zero_grad(); step += 1
                log.append(dict(epoch=ep, step=step, loss=float(loss))); print(json.dumps(log[-1]), flush=True)
    train_seconds = time.monotonic() - began
    model.save_pretrained(str(out / 'adapter'))
    model.eval(); model.gradient_checkpointing_disable(); model.config.use_cache = True
    tok.padding_side = 'left'; pad = tok.pad_token_id if tok.pad_token_id is not None else eos[0]
    rows = json.loads((here / 'dev_inputs.json').read_text())

    def logprob(p_ids, g):
        if not g:
            return None, None
        x = torch.tensor([p_ids + g], device='cuda')
        with torch.inference_mode():
            lg = model(input_ids=x).logits[0, len(p_ids) - 1:-1].float()
        lp = torch.log_softmax(lg, -1).gather(1, torch.tensor(g, device='cuda')[:, None])[:, 0]
        return float(lp.sum()), float(lp.mean())

    def gen(prompts, nret, sample):
        enc = tok(prompts, return_tensors='pt', padding=True).to('cuda')
        opts = dict(do_sample=True, temperature=TEMP, top_p=TOP_P, top_k=0) if sample else dict(do_sample=False)
        with torch.inference_mode():
            res = model.generate(**enc, num_return_sequences=nret, max_new_tokens=MAX_NEW, max_time=CALL_SECONDS,
                                 pad_token_id=pad, **opts)
        outs = []
        for seq in res[:, enc['input_ids'].shape[1]:].tolist():
            cut = next((i for i, x in enumerate(seq) if x in eos), None)
            if cut is not None:
                seq = seq[:cut + 1]
            else:
                while seq and seq[-1] == pad:
                    seq.pop()
            outs.append((seq, cut is not None))
        return outs

    for start in range(0, len(rows), B):
        batch = list(enumerate(rows))[start:start + B]
        prompts = [chat(r['description']) for _, r in batch]
        torch.manual_seed(SEED + start); torch.cuda.manual_seed_all(SEED + start)
        t = time.monotonic()
        for kind, nret, sample in (('greedy', 1, False), ('sample', N, True)):
            try:
                gs = gen(prompts, nret, sample)
                for j, (k, r) in enumerate(batch):
                    p_ids = tok(prompts[j])['input_ids']; drafts = []
                    for seq, done in gs[j * nret:(j + 1) * nret]:
                        s, m = logprob(p_ids, seq)
                        drafts.append(dict(completion=tok.decode(seq, skip_special_tokens=True), tokens=len(seq),
                                           eos_complete=done, logprob_sum=s, logprob_mean=m))
                    (out / 'raw' / f'{k:02d}_{kind}.json').write_text(json.dumps(dict(index=k, id=r['id'], kind=kind, status='ok', drafts=drafts), ensure_ascii=False))
            except Exception as exc:
                for k, r in batch:
                    (out / 'raw' / f'{k:02d}_{kind}.json').write_text(json.dumps(dict(index=k, id=r['id'], kind=kind, status='generation_failed', error=f'{type(exc).__name__}: {str(exc)[:200]}')))
                torch.cuda.empty_cache()
        print(json.dumps(dict(start=start, seconds=round(time.monotonic() - t, 1))), flush=True)
    (out / 'summary.json').write_text(json.dumps(dict(examples=len(ex), steps=step, log=log, train_seconds=train_seconds,
                                                      seconds=time.monotonic() - began, job=os.environ.get('SLURM_JOB_ID'),
                                                      gpu=torch.cuda.get_device_name(0), api=0)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--train', default='train_sft.json'); ap.add_argument('--out', default='out')
    main(ap.parse_args())
