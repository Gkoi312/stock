"""Analyze P0 (V9) reliability experiment results."""
import re, glob, sys

result_dir = sys.argv[1] if len(sys.argv) > 1 else 'eval/results/parallel_20260628_131110'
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
    verdict = 'UNKNOWN'
    total_score = ''
    for line in content.split('\n'):
        sm = re.search(r'(\w+)\s+\S+\s+\(status=(\w+),\s*value=(\S+)\)', line)
        if sm:
            scores[sm.group(1)] = {'status': sm.group(2), 'value': sm.group(3)}
        # Extract verdict from summary line like:
        # "case_006_strong_bullish        PASS      9/9  ..."
        m_summ = re.search(r'(PASS|FAIL)\s+\d+/\d+', line)
        if m_summ:
            verdict = m_summ.group(1)
            ts = re.search(r'(\d+/\d+)', line)
            if ts:
                total_score = ts.group(1)

    if cid not in cases:
        cases[cid] = []
    cases[cid].append({
        'run': run,
        'verdict': verdict,
        'total': total_score,
        'scores': scores,
    })

# Per-case summary
print(f'{"Case":<12} {"R1":>6} {"R2":>6} {"R3":>6} {"R4":>6} {"R5":>6}  {"PASS":>4} {"PASS%":>6}')
print('-' * 65)
for cid in sorted(cases.keys()):
    runs = sorted(cases[cid], key=lambda r: r['run'])
    results = []
    n_pass = 0
    for r in runs:
        v = r['verdict']
        t = r['total']
        if 'PASS' in v:
            n_pass += 1
        marker = 'P' if 'PASS' in v else 'F'
        results.append(f'{t} {marker}')
    pct = n_pass / 5 * 100
    row = ' '.join([f'{r:>6}' for r in results])
    print(f'{cid:<12} {row}  {n_pass:>4} {pct:>5.0f}%')

print()
print('=== Dimension Summary ===')
for dim in ['json_validity', 'factual_consistency', 'debate_quality', 'reasoning_coherence', 'conclusion_plausibility']:
    values = []
    skipped = 0
    errors = 0
    for cid, runs in cases.items():
        for r in runs:
            s = r['scores'].get(dim, {})
            if s.get('status') == 'scored' and s.get('value') not in ('None', None):
                values.append(float(s['value']))
            elif s.get('status') == 'skipped':
                skipped += 1
            elif s.get('status') == 'error':
                errors += 1
    if values:
        avg = sum(values) / len(values)
        var = sum((v - avg)**2 for v in values) / len(values)
        print(f'{dim:<30} avg={avg:.2f} sigma2={var:.3f} n={len(values)} skip={skipped} err={errors}')

# Compare with V8
print()
print('=== V8 vs P0(N=5) PASS Rate ===')
print(f'{"Case":<12} {"V8":>6} {"P0":>8}')
print('-' * 28)
v8_data = {
    'case_006': (0, 2), 'case_007': (1, 2), 'case_009': (1, 2),
    'case_010': (0, 2), 'case_011': (1, 2), 'case_012': (0, 2),
    'case_013': (2, 2), 'case_014': (0, 2), 'case_015': (1, 2),
    'case_016': (1, 2),
}
total_v8_pass = 0
total_p0_pass = 0
for cid in sorted(cases.keys()):
    v8_pass, v8_total = v8_data.get(cid, (0, 2))
    p0_pass = sum(1 for r in cases[cid] if 'PASS' in r['verdict'])
    p0_total = len(cases[cid])
    total_v8_pass += v8_pass
    total_p0_pass += p0_pass
    print(f'{cid:<12} {v8_pass}/{v8_total}     {p0_pass}/{p0_total}')
print('-' * 28)
print(f'{"Total":<12} {total_v8_pass}/20    {total_p0_pass}/50')
