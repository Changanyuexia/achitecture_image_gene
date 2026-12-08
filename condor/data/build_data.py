"""Build training / eval inputs for the convention-conditioned SFT round (2026-12-07 night, new Mac).
Arms (all Qwen3-8B LoRA r16, same recipe as gfull):
  P   : base  -> PAGED train only (1697 rows, 3 epochs), zero-shot prompt (in-domain strong baseline)
  M0  : gfull -> mix (PAGED train x2 + 6000 random Text2Arch gold rows), zero-shot prompt
  M1  : gfull -> same mix rows, prompt carries TF-IDF top-k solved examples from the SAME dataset's training pool
        ("convention examples"; retrieval pool switches by dataset; self and identical descriptions excluded;
        Text2Arch pool also excludes every holdout500 paper, as in build_fewshot.py)
Eval inputs: PAGED test (1154) zero-shot reuse ../primmorph_paged_zeroshot_20261207_v1/inputs.json;
  PAGED test with shots from PAGED train pool -> fs_paged_test.json; Text2Arch holdout500 with shots reuse
  ../primmorph_rag_fewshot_20261207_v1/fs_h100.json, fs_e400.json (identical to the rag_r0/rag_gfull runs).
Shots: same text format as build_fewshot.py; at most K=3 and at most SHOT_CHARS characters (drop from the end)."""
import json, random, re, statistics as st
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

H = Path(__file__).resolve().parent
S = Path(__import__("os").environ.get("PM_ROOT", H.parent))
K, SHOT_CHARS, N_T2A, SEED = 3, 14000, 6000, 20261207


def paper(src):
    return re.split(r'-Figure|-Table', src)[0]


def strip(t):
    t = t.strip(); t = re.sub(r'^```(?:dot)?\s*', '', t); t = re.sub(r'\s*```$', '', t)
    return t.strip()


def fence(d):
    return '```dot\n' + d.strip() + '\n```'


def shots_for(qdescs, pool, exclude_self):
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=400000)
    X = vec.fit_transform([p['description'] for p in pool]); Q = vec.transform(qdescs)
    out = []
    for i, d in enumerate(qdescs):
        s = linear_kernel(Q[i], X).ravel(); order = s.argsort()[::-1]
        txt, srcs = '', []
        for j in order:
            if len(srcs) == K:
                break
            if pool[j]['description'].strip() == d.strip():
                continue  # self / identical description
            block = f'EXAMPLE {len(srcs) + 1}\nDESCRIPTION:\n{pool[j]["description"].strip()}\nDOT:\n{strip(pool[j]["target"])}\n\n'
            if srcs and len(txt) + len(block) > SHOT_CHARS:
                break
            txt += block; srcs.append(pool[j]['source'])
        out.append((txt, srcs))
    return out


def main():
    rng = random.Random(SEED)
    pg = {sp: [json.loads(l) for l in (H / f'paged_{sp}_dot.jsonl').read_text().splitlines() if l.strip()] for sp in ('train', 'test')}
    ptrain = [dict(source=r['id'], description=r['text'], target=fence(r['reference_dot'])) for r in pg['train']]
    t2a = json.loads((S / 'primmorph_goldsft_full_20261206_v1/train_sft.json').read_text())
    hold = [r for p in ('primmorph_rsi_holdout100_20261206_v1/inputs.json', 'primmorph_rsi_holdout_ext400_20261206_v1/inputs.json')
            for r in json.loads((S / p).read_text())]
    hp, hd = {paper(r['id']) for r in hold}, {r['description'].strip() for r in hold}
    t2a_pool = [t for t in t2a if paper(t['source']) not in hp and t['description'].strip() not in hd]
    t2a_mix = rng.sample(t2a_pool, N_T2A)
    # P
    P = [dict(r, dataset='paged') for r in ptrain]
    (H / 'train_P.json').write_text(json.dumps(P, ensure_ascii=False))
    # mix rows (shared by M0/M1)
    mix = [dict(r, dataset='paged') for r in ptrain] * 2 + [dict(r, dataset='t2a') for r in t2a_mix]
    rng.shuffle(mix)
    (H / 'train_M0.json').write_text(json.dumps(mix, ensure_ascii=False))
    sp = shots_for([r['description'] for r in ptrain], ptrain, True)
    st_ = shots_for([r['description'] for r in t2a_mix], t2a_pool, True)
    pmap = {r['source']: s for r, s in zip(ptrain, sp)}; tmap = {r['source']: s for r, s in zip(t2a_mix, st_)}
    M1 = [dict(r, shots=(pmap if r['dataset'] == 'paged' else tmap)[r['source']][0]) for r in mix]
    assert all(r['source'] not in (pmap if r['dataset'] == 'paged' else tmap)[r['source']][1] for r in mix)
    (H / 'train_M1.json').write_text(json.dumps(M1, ensure_ascii=False))
    # PAGED test with shots (pool = PAGED train only)
    tin = json.loads((S / 'primmorph_paged_zeroshot_20261207_v1/inputs.json').read_text())
    ts = shots_for([r['description'] for r in tin], ptrain, False)
    (H / 'fs_paged_test.json').write_text(json.dumps([dict(id=r['id'], description=r['description'], shots=s, shot_sources=src)
                                                      for r, (s, src) in zip(tin, ts)], ensure_ascii=False))
    print(dict(P=len(P), mix=len(mix), t2a_pool=len(t2a_pool), M1_shot_chars=round(st.mean(len(r['shots']) for r in M1)),
               paged_test_shot_chars=round(st.mean(len(s) for s, _ in ts)), paged_test_shots=round(st.mean(len(x) for _, x in ts), 2)))


if __name__ == '__main__':
    main()
