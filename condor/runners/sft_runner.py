"""LoRA SFT for the convention-conditioned round (2026-12-07). Same recipe as the gfull run (restem_runner.py:
Qwen3-8B bf16, LoRA r16/alpha32/dropout.05 on all attn+MLP proj, AdamW lr1e-4, 5-step warmup then linear decay to .1,
grad-accum 8, clip 1.0, non-thinking chat template, loss on target + <|im_end|> only). Differences: optional init from
an existing adapter (continued training), MAXLEN 8192, rows with a 'shots' field use the retrieval few-shot prompt
(identical string to fewshot_runner.py), and no built-in eval (evaluation is separate gen_runner.py jobs).
Usage: sft_runner.py TRAIN_JSON OUT_DIR EPOCHS INIT_ADAPTER|base
v2 (2026-12-08, multi-base): PM_MODEL (snapshot dir, default Qwen3-8B), PM_SEED (default 20261207). End-of-turn token is
read from the model's own chat template (Qwen <|im_end|>, Llama <|eot_id|>, Mistral </s>); when the rendered template
already starts with BOS the tokenizer does not add a second one. With PM_MODEL/PM_SEED unset everything is identical
to v1 (checked by check_v2_equiv.py)."""
import json, os, random, sys, time
from pathlib import Path

SNAPSHOT = os.environ.get('PM_MODEL', '/projects/0/prjs1226/.cache/hub/models--Qwen--Qwen3-8B/snapshots/b968826d9c46dd6066d109eabc6255188de91218')
PREFIX = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
          'Preserve component instances, labels, containment and directed relationships. '
          'Use readable layout and return only complete DOT code.\nDESCRIPTION:\n')
INSTR = ('Generate a complete editable Graphviz DOT diagram faithfully representing the description. '
         'Preserve component instances, labels, containment and directed relationships. '
         'Use readable layout and return only complete DOT code.\n'
         'Below are solved examples for similar descriptions; follow their conventions for node granularity, labels and edges.\n\n')
LR, ACCUM, MAXLEN, RANK = 1e-4, 8, 8192, 16
SEED = int(os.environ.get('PM_SEED', 20261207))


CARD_HEAD = 'Target convention for this dataset:\n'


def user_text(r):
    """Without 'card' the strings are byte-identical to fewshot_runner.prompt / resume_greedy_runner PREFIX."""
    card = (CARD_HEAD + r['card'].strip() + '\n\n') if r.get('card') else ''
    if r.get('shots'):
        return INSTR + card + r['shots'] + 'Now the target.\nDESCRIPTION:\n' + r['description']
    return (PREFIX[:-len('DESCRIPTION:\n')] + card + 'DESCRIPTION:\n' + r['description']) if card else PREFIX + r['description']


def load_tokenizer(path=None):
    """Mistral tokenizers need fix_mistral_regex=True (transformers warns of wrong pre-tokenization otherwise); a snapshot
    whose tokenizer_config carries no chat template but ships chat_template.jinja gets that file. Qwen: unchanged."""
    from transformers import AutoTokenizer
    path = path or SNAPSHOT
    kw = dict(fix_mistral_regex=True) if 'mistral' in str(path).lower() else {}
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, **kw)
    jinja = Path(path) / 'chat_template.jinja'
    if not tok.chat_template and jinja.exists():
        tok.chat_template = jinja.read_text()
    return tok


def chat(tok, text):
    return tok.apply_chat_template([{'role': 'user', 'content': text}], tokenize=False, add_generation_prompt=True,
                                   enable_thinking=False)


def add_specials(tok, s):
    """False when the tokenizer's own prefix tokens (BOS, GLM [gMASK]<sop>) are already written by the chat template;
    Qwen adds none, so its ids are unchanged from v1."""
    a = tok(s, add_special_tokens=False)['input_ids']; b = tok(s)['input_ids']; extra = len(b) - len(a)
    return not (extra > 0 and b[:extra] == a[:extra])


def encode_prompt(tok, s):
    return tok(s, add_special_tokens=add_specials(tok, s))['input_ids']


def end_of_turn_id(tok):
    s = tok.apply_chat_template([{'role': 'user', 'content': 'hi'}, {'role': 'assistant', 'content': 'XQZ'}], tokenize=False,
                                enable_thinking=False)
    i = tok(s.split('XQZ', 1)[1], add_special_tokens=False)['input_ids'][0]
    assert i in tok.all_special_ids, (i, tok.convert_ids_to_tokens(i))
    return i


def main(train, out, epochs, init):
    epochs = int(epochs); out = Path(out); out.mkdir(parents=True, exist_ok=False)
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model, PeftModel
    torch.manual_seed(SEED); random.seed(SEED)
    tok = load_tokenizer()
    model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True, dtype=torch.bfloat16, attn_implementation='sdpa').to('cuda')
    im_end = end_of_turn_id(tok)
    print(json.dumps(dict(model=SNAPSHOT, seed=SEED, end_token=tok.convert_ids_to_tokens(im_end))), flush=True)
    ex, trunc = [], 0
    for r in json.loads(Path(train).read_text()):
        p = encode_prompt(tok, chat(tok, user_text(r)))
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
    (out / 'train_log.json').write_text(json.dumps(dict(log=log, seconds=time.monotonic() - t0, examples=len(ex), truncated=trunc, init=init, model=SNAPSHOT, seed=SEED)))
    print(json.dumps(dict(done=True, steps=step, seconds=round(time.monotonic() - t0))), flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
