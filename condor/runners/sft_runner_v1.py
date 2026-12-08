"""LoRA SFT for the convention-conditioned round (2026-12-07). Same recipe as the gfull run (restem_runner.py:
Qwen3-8B bf16, LoRA r16/alpha32/dropout.05 on all attn+MLP proj, AdamW lr1e-4, 5-step warmup then linear decay to .1,
grad-accum 8, clip 1.0, non-thinking chat template, loss on target + <|im_end|> only). Differences: optional init from
an existing adapter (continued training), MAXLEN 8192, rows with a 'shots' field use the retrieval few-shot prompt
(identical string to fewshot_runner.py), and no built-in eval (evaluation is separate gen_runner.py jobs).
Usage: sft_runner.py TRAIN_JSON OUT_DIR EPOCHS INIT_ADAPTER|base"""
import json, random, sys, time
from pathlib import Path

SNAPSHOT = '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218'
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
INSTR = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
         'Preserve component instances, labels, containment and directed relationships. '
         'Use readable layout and return only complete DOT code.\n'
         'Below are solved examples for similar descriptions; follow their conventions for node granularity, labels and edges.\n\n')
LR, ACCUM, MAXLEN, RANK, SEED = 1e-4, 8, 8192, 16, 20261207


CARD_HEAD = 'Target convention for this dataset:\n'


def user_text(r):
    """Without 'card' the strings are byte-identical to fewshot_runner.prompt / resume_greedy_runner PREFIX."""
    card = (CARD_HEAD + r['card'].strip() + '\n\n') if r.get('card') else ''
    if r.get('shots'):
        return INSTR + card + r['shots'] + 'Now the target.\nDESCRIPTION:\n' + r['description']
    return (PREFIX[:-len('DESCRIPTION:\n')] + card + 'DESCRIPTION:\n' + r['description']) if card else PREFIX + r['description']


def main(train, out, epochs, init):
    epochs = int(epochs); out = Path(out); out.mkdir(parents=True, exist_ok=False)
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model, PeftModel
    torch.manual_seed(SEED); random.seed(SEED)
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16, attn_implementation='sdpa').to('cuda')
    im_end = tok.convert_tokens_to_ids('<|im_end|>')
    ex, trunc = [], 0
    for r in json.loads(Path(train).read_text()):
        p = tok(tok.apply_chat_template([{'role': 'user', 'content': user_text(r)}], tokenize=False, add_generation_prompt=True,
                                        enable_thinking=False))['input_ids']
        t = tok(r['target'], add_special_tokens=False)['input_ids'] + [im_end]
        trunc += len(p) + len(t) > MAXLEN
        ex.append(((p + t)[:MAXLEN], ([-100] * len(p) + t)[:MAXLEN]))
    print(json.dumps(dict(examples=len(ex), truncated=trunc, mean_len=sum(len(a) for a, _ in ex) / len(ex))), flush=True)
    model.gradient_checkpointing_enable(); model.enable_input_require_grads()
    if init != 'base':
        model = PeftModel.from_pretrained(model, init, is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(r=RANK, lora_alpha=2 * RANK, lora_dropout=0.05, task_type='CAUSAL_LM',
                                                 target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=0.0)
    total = epochs * len(ex) // ACCUM; step = 0; t0 = time.monotonic(); log = []
    model.train()
    for ep in range(epochs):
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
                log.append(dict(epoch=ep, step=step, loss=float(loss)))
                if step % 20 == 0:
                    print(json.dumps(dict(log[-1], seconds=round(time.monotonic() - t0))), flush=True)
    model.save_pretrained(str(out / 'adapter'))
    (out / 'train_log.json').write_text(json.dumps(dict(log=log, seconds=time.monotonic() - t0, examples=len(ex), truncated=trunc, init=init)))
    print(json.dumps(dict(done=True, steps=step, seconds=round(time.monotonic() - t0))), flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
