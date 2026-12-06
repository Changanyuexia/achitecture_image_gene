"""Text2Arch scoring with the OFFICIAL README evaluation script (evaluations/text_metrics.py), 2026-12-06.

The official repo's README ("Evaluate results") uses evaluations/text_metrics.py, threshold 0.5. Its graph part differs
from evaluations/graph_metrics.py (which all our earlier numbers used):
  * node match kept only if similarity > threshold (strict); node P/R similarity-weighted;
  * edge P/R are computed on the adjacency of the MATCHED node subgraph only: reference edges with an unmatched
    endpoint are not counted as misses, predicted edges with an unmatched endpoint are not false positives;
  * there is no Edge F1 column; files whose prediction does not parse are SKIPPED from the mean by default
    (--assign_zero_on_error turns that into a zero row);
  * DOT is read from files with networkx.nx_agraph.read_dot.
This module imports text_metrics.py UNCHANGED (text-only dependencies are stubbed because they are unused here) and
calls its graph functions. DOT strings are loaded exactly as nx_agraph.read_dot does (pygraphviz AGraph ->
from_agraph), but from a string instead of a file, because read_dot leaks a file handle per parse failure. Edge F1 is reported two ways because the paper's formula is not in
the code: mean of per-item 2PR/(P+R) and 2PR/(P+R) of the mean P and mean R.
"""
import importlib.util
from pathlib import Path
import statistics
import sys
import types

ROOT = Path(__file__).resolve().parents[2]
TM_PATH = ROOT / 'research/external_repos/text2arch_official_20261111/evaluations/text_metrics.py'
THRESHOLD = 0.5


def _stub(name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules.setdefault(name, m)


def _load():
    for name in ('Levenshtein', 'rouge_score', 'rouge_score.rouge_scorer', 'nltk', 'nltk.translate',
                 'nltk.translate.chrf_score', 'codebleu'):
        try:
            importlib.import_module(name)
        except Exception:
            _stub(name)
    sys.modules['rouge_score'].rouge_scorer = sys.modules['rouge_score.rouge_scorer']
    for mod, attr in (('nltk.translate.chrf_score', 'sentence_chrf'), ('codebleu', 'calc_codebleu')):
        if not hasattr(sys.modules[mod], attr):
            setattr(sys.modules[mod], attr, None)
    spec = importlib.util.spec_from_file_location('t2a_text_metrics', TM_PATH)
    tm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tm)
    return tm


TM = _load()


def load_dot_string(s):
    """Same as networkx.nx_agraph.read_dot (AGraph -> from_agraph -> clear) on a string; None on failure."""
    import pygraphviz
    from networkx.drawing.nx_agraph import from_agraph
    try:
        A = pygraphviz.AGraph(string=s)
    except Exception:
        return None
    try:
        return from_agraph(A)
    except Exception:
        return None
    finally:
        A.clear(); A.close()


def item(gt_dot, pred_dot, threshold=THRESHOLD):
    """Official per-file graph metrics. status: ok | pred_empty | pred_unparsable | gt_unparsable."""
    if not pred_dot or not str(pred_dot).strip():
        return dict(status='pred_empty')
    gg, pg = load_dot_string(gt_dot), load_dot_string(pred_dot)
    if gg is None:
        return dict(status='gt_unparsable')
    if pg is None:
        return dict(status='pred_unparsable')
    m = TM.find_matching_nodes_hungarian(gg, pg, threshold)
    npr, nrc, nf1 = TM.calculate_node_metrics(gg, pg, m)
    ep, er, jac = TM.calculate_edge_metrics(gg, pg, m)
    ef1 = 2 * ep * er / (ep + er) if ep + er > 0 else 0.0
    return dict(status='ok', node_p=float(npr), node_r=float(nrc), node_f1=float(nf1), edge_p=float(ep),
                edge_r=float(er), edge_f1=float(ef1), jaccard=float(jac), node_matches=len(m))


KEYS = ('node_p', 'node_r', 'node_f1', 'edge_p', 'edge_r', 'edge_f1', 'jaccard')


def aggregate(rows):
    """rows: list of item() dicts. Returns official-default (skip failures) and zero-on-error aggregates."""
    ok = [r for r in rows if r['status'] == 'ok']
    zero = [r if r['status'] == 'ok' else dict(r, **{k: 0.0 for k in KEYS}) for r in rows if r['status'] != 'gt_unparsable']

    def agg(rs):
        if not rs:
            return None
        m = {k: statistics.mean(r[k] for r in rs) for k in KEYS}
        m['edge_f1_of_means'] = 2 * m['edge_p'] * m['edge_r'] / (m['edge_p'] + m['edge_r']) if m['edge_p'] + m['edge_r'] else 0.0
        m['node_f1_of_means'] = 2 * m['node_p'] * m['node_r'] / (m['node_p'] + m['node_r']) if m['node_p'] + m['node_r'] else 0.0
        m['n'] = len(rs)
        return m
    status = {}
    for r in rows:
        status[r['status']] = status.get(r['status'], 0) + 1
    return dict(skip_failures_official_default=agg(ok), zero_on_error=agg(zero), status=status)
