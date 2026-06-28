"""Extract reasoning_coherence judge details from P0 experiment."""
import json, glob, os

result_dir = 'eval/results/parallel_20260628_131110'

records = []
for case_dir in sorted(glob.glob(f'{result_dir}/case_*')):
    if not os.path.isdir(case_dir):
        continue
    for jp in sorted(glob.glob(f'{case_dir}/eval_*.json')):
        with open(jp, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, list):
            data = data[0]

        scores = data.get('scores', {})
        r = scores.get('reasoning_coherence', {})
        if not r:
            continue

        value = r.get('value')
        details = r.get('details', {}) or {}

        records.append({
            'case': data.get('case_id', ''),
            'file': os.path.basename(jp),
            'value': value,
            'data_support_score': details.get('data_support_score'),
            'logic_chain_score': details.get('logic_chain_score'),
            'risk_coverage_score': details.get('risk_coverage_score'),
            'data_support_reason': details.get('data_support_reason', ''),
            'logic_chain_reason': details.get('logic_chain_reason', ''),
            'risk_coverage_reason': details.get('risk_coverage_reason', ''),
        })

print(f"Total records: {len(records)}")

# Per-score distribution
print(f"\n{'='*60}")
print("SCORE DISTRIBUTION")
print(f"{'='*60}")
for v in [2, 1, 0]:
    grp = [r for r in records if r['value'] == v]
    print(f"Score={v}: {len(grp)}/{len(records)} ({len(grp)/len(records)*100:.0f}%)")

# Sub-dimension averages
print(f"\n{'='*60}")
print("SUB-DIMENSION BREAKDOWN")
print(f"{'='*60}")
for sd, label in [('data_support_score', 'data_support'), ('logic_chain_score', 'logic_chain'), ('risk_coverage_score', 'risk_coverage')]:
    vals = [r[sd] for r in records if r[sd] is not None]
    if vals:
        print(f'{label}: avg={sum(vals)/len(vals):.2f}, 0s={vals.count(0)}, 1s={vals.count(1)}, 2s={vals.count(2)}')

# Per-case sub-dimension averages
print(f"\n{'='*60}")
print("PER-CASE SUB-DIMENSION AVERAGES")
print(f"{'='*60}")
cases = {}
for r in records:
    cid = r['case']
    if cid not in cases:
        cases[cid] = []
    cases[cid].append(r)

print(f'{"Case":<20} {"n":>3} {"value":>6} {"data":>6} {"logic":>6} {"risk":>6}')
print('-' * 52)
for cid in sorted(cases.keys()):
    rr = cases[cid]
    n = len(rr)
    avg_val = sum(r['value'] for r in rr if r['value'] is not None) / n
    avg_data = sum(r['data_support_score'] for r in rr if r['data_support_score'] is not None) / n
    avg_logic = sum(r['logic_chain_score'] for r in rr if r['logic_chain_score'] is not None) / n
    avg_risk = sum(r['risk_coverage_score'] for r in rr if r['risk_coverage_score'] is not None) / n
    print(f'{cid:<20} {n:>3} {avg_val:>5.1f} {avg_data:>5.1f} {avg_logic:>5.1f} {avg_risk:>5.1f}')

# Show examples: all score=0 reasons and some score=1 reasons
print(f"\n{'='*60}")
print("SCORE=0 REASONS (all)")
print(f"{'='*60}")
for r in records:
    if r['value'] == 0:
        print(f"\n{r['case']} | data={r['data_support_score']} logic={r['logic_chain_score']} risk={r['risk_coverage_score']}")
        print(f"  data_support: {r['data_support_reason'][:200]}")
        print(f"  logic_chain:  {r['logic_chain_reason'][:200]}")
        print(f"  risk_coverage: {r['risk_coverage_reason'][:200]}")

print(f"\n{'='*60}")
print("SCORE=1 REASONS (sample of 5)")
print(f"{'='*60}")
grp1 = [r for r in records if r['value'] == 1]
for r in grp1[:5]:
    print(f"\n{r['case']} | data={r['data_support_score']} logic={r['logic_chain_score']} risk={r['risk_coverage_score']}")
    print(f"  data_support: {r['data_support_reason'][:200]}")
    print(f"  logic_chain:  {r['logic_chain_reason'][:200]}")
    print(f"  risk_coverage: {r['risk_coverage_reason'][:200]}")
