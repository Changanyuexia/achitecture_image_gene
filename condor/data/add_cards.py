"""Second pass (2026-12-07 night, after the literature review): (1) condition on a written convention card per dataset
instead of a bare dataset tag, (2) oversample PAGED rows with branching (any gateway: n_gateways > 0) x3, others x1
(replaces the uniform x2 of build_data.py; Text2Arch 6000 rows unchanged), (3) write card-carrying eval inputs.
M0 = card only; M1 = card + retrieval examples. P (PAGED-only, no card) unchanged. Reads build_data.py outputs."""
import json, random
from pathlib import Path

H = Path(__file__).resolve().parent
S = Path(__import__('os').environ.get('PM_ROOT', H.parent))
CARDS = {
    'paged': ('Business process graph (PAGED). One node per activity/step, labelled with the short verb phrase used in the '
              'text (e.g. "Check credit history"). Add one node "START" for the start event and one node "END" for all end '
              'events. Do NOT draw gateways (XOR/AND/OR decisions, parallel splits/joins), data objects, actors/lanes or notes '
              'as nodes. Instead connect each activity directly to every activity that can come next: a decision or parallel '
              'split is one activity with several outgoing edges, a join is several incoming edges, a loop is an edge back to an '
              'earlier activity. No edge labels, no attributes.'),
    't2a': ('Technical architecture diagram (Text2Arch). One node per component, module, layer, operation or data item '
            'named in the description, labelled with its name as written; repeated instances (e.g. two "Conv" blocks) are '
            'separate nodes. Directed edges follow the data/control flow described, from producer to consumer. Keep '
            'labels short; no edge labels unless the description names them.'),
}
SEED = 20261207


def main():
    rng = random.Random(SEED)
    ng = {json.loads(l)['id']: json.loads(l)['n_gateways'] for l in (H / 'paged_train_dot.jsonl').read_text().splitlines() if l.strip()}
    old = json.loads((H / 'train_M1.json').read_text())
    shots = {(r['dataset'], r['source']): r['shots'] for r in old}
    paged = sorted({r['source'] for r in old if r['dataset'] == 'paged'}); t2a = [r for r in old if r['dataset'] == 't2a']
    base = {r['source']: r for r in old if r['dataset'] == 'paged'}
    rows = [base[s] for s in paged for _ in range(3 if ng[s] > 0 else 1)] + t2a
    rng.shuffle(rows)
    M0 = [{k: v for k, v in r.items() if k != 'shots'} | dict(card=CARDS[r['dataset']]) for r in rows]
    M1 = [dict(r, card=CARDS[r['dataset']], shots=shots[(r['dataset'], r['source'])]) for r in rows]
    (H / 'train_M0.json').write_text(json.dumps(M0, ensure_ascii=False)); (H / 'train_M1.json').write_text(json.dumps(M1, ensure_ascii=False))
    ev = {
        't2a_h100_card.json': (S / 'primmorph_rsi_holdout100_20261206_v1/inputs.json', 't2a'),
        't2a_e400_card.json': (S / 'primmorph_rsi_holdout_ext400_20261206_v1/inputs.json', 't2a'),
        'paged_card.json': (S / 'primmorph_paged_zeroshot_20261207_v1/inputs.json', 'paged'),
        'fs_t2a_h100_card.json': (S / 'primmorph_rag_fewshot_20261207_v1/fs_h100.json', 't2a'),
        'fs_t2a_e400_card.json': (S / 'primmorph_rag_fewshot_20261207_v1/fs_e400.json', 't2a'),
        'fs_paged_card.json': (H / 'fs_paged_test.json', 'paged'),
    }
    for fn, (src, ds) in ev.items():
        (H / fn).write_text(json.dumps([dict(r, card=CARDS[ds]) for r in json.loads(Path(src).read_text())], ensure_ascii=False))
    print(dict(rows=len(rows), paged_rows=len(rows) - len(t2a), paged_branched=sum(ng[s] > 0 for s in paged), paged_unique=len(paged)))


if __name__ == '__main__':
    main()
