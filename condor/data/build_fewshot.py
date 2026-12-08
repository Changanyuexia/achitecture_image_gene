"""Build retrieval few-shot inputs (2026-12-07).
TF-IDF (word 1-2gram, sublinear) cosine over training descriptions; pool excludes any paper (arXiv id) that appears
in the holdout500, and identical descriptions. Top-K examples (desc + gold DOT) are put before the query.
Usage: build_fewshot.py TRAIN_JSON OUT_JSON K INPUTS_JSON..."""
import json, re, sys
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

def paper(src):
    return re.split(r'-Figure|-Table', src)[0]

def strip(t):
    t = t.strip()
    t = re.sub(r'^```(?:dot)?\s*', '', t); t = re.sub(r'\s*```$', '', t)
    return t.strip()

def main(train_p, out_p, k, inputs):
    k = int(k)
    rows = [r for p in inputs for r in json.load(open(p))]
    hold_papers = {paper(r['id']) for r in rows}
    hold_desc = {r['description'].strip() for r in rows}
    train = json.load(open(train_p))
    pool = [t for t in train if paper(t['source']) not in hold_papers and t['description'].strip() not in hold_desc]
    print(dict(train=len(train), pool=len(pool), excluded=len(train) - len(pool), queries=len(rows)))
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=400000)
    X = vec.fit_transform([t['description'] for t in pool])
    Q = vec.transform([r['description'] for r in rows])
    out, sims = [], []
    for i, r in enumerate(rows):
        s = linear_kernel(Q[i], X).ravel()
        idx = s.argsort()[::-1][:k]
        ex = [pool[j] for j in idx]; sims.append([round(float(s[j]), 4) for j in idx])
        shots = ''.join(f'EXAMPLE {n + 1}\nDESCRIPTION:\n{e["description"].strip()}\nDOT:\n{strip(e["target"])}\n\n' for n, e in enumerate(ex))
        out.append(dict(id=r['id'], description=r['description'], shots=shots, shot_sources=[e['source'] for e in ex], sims=sims[-1]))
    json.dump(out, open(out_p, 'w'), ensure_ascii=False)
    import statistics as st
    print(dict(mean_top1=round(st.mean(x[0] for x in sims), 4), mean_shot_chars=round(st.mean(len(o['shots']) for o in out))))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
