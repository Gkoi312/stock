"""Deep analysis: per-case per-dimension breakdown."""
import re, glob

result_dir = 'eval/results/parallel_20260628_131110'
cases = {}

for log_path in sorted(glob.glob(f'{result_dir}/*_run*.log')):
    fname = log_path.replace('\\', '/').split('/')[-1]
    m = re.match(r'(case_\d+)_run(\d)', fname)
    if not m:
        continue
    cid, run = m.group(1), int(m.group(2))

    with open(log_path, 'r', encoding='utf-8') as f:
        content = f.read()

    scores = {}
    for line in content.split('\n'):
        sm = re.search(r'(\w+)\s+\S+\s+\(status=(\w+),\s*value=(\S+)\)', line)
        if sm:
            scores[sm.group(1)] = {'status': sm.group(2), 'value': sm.group(3)}

    if cid not in cases:
        cases[cid] = []
    cases[cid].append({'run': run, 'scores': scores})

dims = ['json_validity', 'factual_consistency', 'debate_quality', 'reasoning_coherence', 'conclusion_plausibility']

# Per-case per-dimension avg
print(f"{'Case':<12}", end='')
for d in dims:
    print(f" {d[:6]:>7}", end='')
print(f"  {'avg_total':>9}")
print('-' * 90)

for cid in sorted(cases.keys()):
    runs = sorted(cases[cid], key=lambda r: r['run'])
    dim_avgs = {}
    totals = []
    for r in runs:
        total = 0
        for d in dims:
            s = r['scores'].get(d, {})
            v = s.get('value')
            if v not in ('None', None):
                total += int(v)
        totals.append(total)
    avg_total = sum(totals) / len(totals)
    print(f'{cid:<12}', end='')
    for d in dims:
        vals = []
        for r in runs:
            s = r['scores'].get(d, {})
            v = s.get('value')
            if v not in ('None', None):
                vals.append(float(v))
        if vals:
            avg = sum(vals) / len(vals)
            print(f' {avg:7.2f}', end='')
        else:
            print(f' {"N/A":>7}', end='')
    print(f'  {avg_total:7.1f}/9')

# identify the bottleneck dimension
print()
print("=== Bottleneck analysis ===")
print("(dimensions where avg < 2.0 per case)")
for cid in sorted(cases.keys()):
    bottlenecks = []
    for d in dims:
        vals = []
        for r in cases[cid]:
            s = r['scores'].get(d, {})
            v = s.get('value')
            if v not in ('None', None):
                vals.append(float(v))
        avg = sum(vals) / len(vals) if vals else 0
        if avg < 2.0:
            bottlenecks.append(f'{d}={avg:.1f}')
    if bottlenecks:
        print(f'{cid:<12} bottlenecks: {", ".join(bottlenecks)}')
