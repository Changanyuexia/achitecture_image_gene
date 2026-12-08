"""CPU check (tokenizers only): v2 prompt/target ids == v1 for Qwen3-8B on real rows; per-model template sanity."""
import json, sys, importlib.util, glob
from pathlib import Path
from transformers import AutoTokenizer
H = Path(__file__).resolve().parent
def load(n, f):
    sp = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
v1 = load('v1', H / 'sft_runner_v1.py'); v2 = load('v2', H / 'sft_runner.py')
C = Path('/scratch-shared/qmeng1/primmorph_convsft_20261207_v1')
rows = json.loads((C / 'train_M1.json').read_text())[:40] + json.loads((C / 'train_P.json').read_text())[:20] + \
       json.loads(Path('/scratch-shared/qmeng1/primmorph_goldsft_full_20261206_v1/train_sft.json').read_text())[:20]
tok = AutoTokenizer.from_pretrained(v1.SNAPSHOT, local_files_only=True); assert v2.load_tokenizer().chat_template == tok.chat_template
im1 = tok.convert_tokens_to_ids('<|im_end|>'); im2 = v2.end_of_turn_id(tok); assert im1 == im2
for r in rows:
    p1 = tok(tok.apply_chat_template([{'role': 'user', 'content': v1.user_text(r)}], tokenize=False, add_generation_prompt=True, enable_thinking=False))['input_ids']
    p2 = v2.encode_prompt(tok, v2.chat(tok, v2.user_text(r)))
    assert p1 == p2
print('qwen3-8b v1==v2 on', len(rows), 'rows; seed', v2.SEED)
hub = '/projects/0/prjs1226/.cache/hub/'
for name in sys.argv[1:]:
    snap = sorted(glob.glob(hub + f'models--{name}/snapshots/*'))[-1]
    try:
        t = v2.load_tokenizer(snap); s = v2.chat(t, 'DESCRIPTION: a -> b')
        s2 = v2.chat(t, 'DESCRIPTION: a -> b'); assert s == s2
    except Exception as e:
        print(name, 'FAILED', repr(e)[:200]); continue
    ids = v2.encode_prompt(t, s)
    try:
        eot = t.convert_ids_to_tokens(v2.end_of_turn_id(t))
    except Exception as e:
        eot = 'n/a (' + type(e).__name__ + ')'
    print(name, '| end', eot, '| addspec', v2.add_specials(t, s),
          '| head', t.convert_ids_to_tokens(ids[:4]), '| tail', repr(s[-40:]), '| pad', t.pad_token)
