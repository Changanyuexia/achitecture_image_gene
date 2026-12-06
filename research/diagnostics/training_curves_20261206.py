"""Training-curve audit (2026-12-06), CPU only. Reads the per-update logs of every LoRA run (summary.json 'log', or the
running job's slurm .out) fetched to research/results/training_curves_20261206_v1/raw/.
Caveats built into the runner (restem_runner.py / dpo_runner.py): the logged loss is the loss of the LAST micro-batch
of each accumulation window (1 example), not the window mean, so curves are noisy; no grad_norm or eval loss is
logged; LR is not logged but is deterministic: LR * min(1,(step+1)/5) * max(.1, 1-step/total).
Outputs: paper/research/figs/training_curves_20261206.png, <dir>/curves_downsampled.csv (<=60 points per run, EMA-smoothed
loss alongside raw window means), <dir>/audit.json."""
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / 'research/results/training_curves_20261206_v1'
RUNS = {  # name: (file, examples, epochs, lr)
    'r1 SFT (ReST)': ('r1.summary.json', None, 2, 1e-4), 'r2 SFT (ReST)': ('r2.summary.json', None, 2, 1e-4),
    'DPO (r3)': ('dpo.summary.json', None, 1, None), 'gold SFT 208': ('g208.summary.json', None, 2, 1e-4),
    'gold SFT 879': ('g879.summary.json', None, 2, 1e-4), 'gold SFT 2000': ('g2000.summary.json', None, 2, 1e-4),
    'gold SFT full (running)': ('gfull.slurm.out', 63795, 1, 1e-4)}


def load(fn):
    p = D / 'raw' / fn
    if fn.endswith('.out'):
        return [json.loads(x) for x in p.read_text().splitlines() if x.startswith('{"epoch"')], None
    s = json.loads(p.read_text())
    return s['log'], s.get('examples')


def ema(xs, a=0.05):
    out, m = [], None
    for x in xs:
        m = x if m is None else (1 - a) * m + a * x
        out.append(m)
    return out


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 4, figsize=(20, 8.5)); axes = axes.ravel()
    csv = ['run,step,loss_window_mean,loss_ema,lr,margin']
    audit = {}
    for ax, (name, (fn, n_ex, epochs, lr)) in zip(axes, RUNS.items()):
        log, ex = load(fn); ex = ex or n_ex
        steps = [r['step'] for r in log]; loss = [r['loss'] for r in log]
        total = epochs * ex // 8 if ex else steps[-1]
        alpha = min(0.3, max(0.01, 8 / len(loss))); sm = ema(loss, alpha)
        ax.plot(steps, loss, lw=.4, alpha=.35, color='#888'); ax.plot(steps, sm, lw=1.6, color='#1f4e79', label=f'loss (EMA {alpha:.2f})')
        if 'margin' in log[0]:
            ax2 = ax.twinx(); ax2.plot(steps, ema([r['margin'] for r in log], alpha), color='#b5543c', lw=1.2, label='margin (EMA)'); ax2.set_ylabel('DPO margin', color='#b5543c')
        ep_b = [r['step'] for a, r in zip(log, log[1:]) if r['epoch'] != a['epoch']]
        for b in ep_b:
            ax.axvline(b, color='#c0392b', ls='--', lw=.8)
        ax.set_title(f'{name}\n{ex} ex, {steps[-1]}/{total} updates', fontsize=10); ax.set_xlabel('optimizer update'); ax.set_ylabel('loss (1 micro-batch)')
        ax.grid(alpha=.25)
        # anomalies
        nan = sum(x != x or x == float('inf') for x in loss)
        q = max(1, len(loss) // 10)
        first, last = statistics.mean(loss[:q]), statistics.mean(loss[-q:])
        med = statistics.median(loss); spikes = sum(x > 5 * med for x in loss)
        per_ep = {}
        for r in log:
            per_ep.setdefault(r['epoch'], []).append(r['loss'])
        a = dict(updates=steps[-1], planned=total, examples=ex, first10pct=first, last10pct=last, min=min(loss), nan=nan,
                 spikes_gt5x_median=spikes, epoch_means={k: statistics.mean(v) for k, v in per_ep.items()})
        if name.startswith('gold SFT full'):
            w = 500
            a['window_means_500'] = [round(statistics.mean(loss[i:i + w]), 4) for i in range(0, len(loss), w)]
        audit[name] = a
        idx = sorted(set(int(i * (len(log) - 1) / 59) for i in range(60)))
        for i in idx:
            s = steps[i]; w = loss[max(0, i - 3):i + 4]
            lr_s = '' if lr is None else f'{lr * min(1.0, s / 5) * max(0.1, 1 - (s - 1) / max(1, total)):.2e}'
            csv.append(f"{name},{s},{statistics.mean(w):.4f},{sm[i]:.4f},{lr_s},{log[i].get('margin', '') if 'margin' in log[i] else ''}")
    axes[-1].axis('off')
    axes[-1].text(0, .95, 'Logged loss = last micro-batch of each 8-example window\n(noisy); grey = raw, blue = EMA (alpha = 8/n, in [.01,.3]).\n'
                  'Red dashed = epoch boundary. No eval loss / grad_norm logged.\nLR: 5-step warmup, linear decay to 10% of 1e-4.\n'
                  'Loss on assistant tokens only (prompt masked -100),\n<|im_end|> included in the target.', va='top', fontsize=10)
    fig.tight_layout(); out = ROOT / 'paper/research/figs/training_curves_20261206.png'
    fig.savefig(out, dpi=130)
    (D / 'curves_downsampled.csv').write_text('\n'.join(csv) + '\n')
    (D / 'audit.json').write_text(json.dumps(audit, indent=1))
    for k, v in audit.items():
        print(k, json.dumps({x: (round(y, 4) if isinstance(y, float) else y) for x, y in v.items() if x != 'window_means_500'}))
    print('gfull 500-step window means', audit['gold SFT full (running)'].get('window_means_500'))


if __name__ == '__main__':
    main()
