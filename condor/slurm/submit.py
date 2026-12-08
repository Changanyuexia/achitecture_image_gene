"""Submit plan.tsv in order (dep column = earlier job name, afterok). Appends job=id to submitted_jobs.txt."""
import csv, subprocess, sys
ids = {}
rows = list(csv.DictReader(open('plan.tsv'), delimiter='\t'))
assert all(r['dep'] == '' or r['dep'] in {x['job'] for x in rows} for r in rows)
for r in rows:
    cmd = ['sbatch', '--parsable'] + ([f"--dependency=afterok:{ids[r['dep']]}"] if r['dep'] else []) + [r['job'] + '.slurm']
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        print('FAILED', r['job'], out.stderr.strip()); sys.exit(1)
    ids[r['job']] = out.stdout.strip().split(';')[0]
    open('submitted_jobs.txt', 'a').write(f"{r['job']}={ids[r['job']]}\n")
print('submitted', len(ids))
