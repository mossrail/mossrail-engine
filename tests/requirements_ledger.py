from collections import Counter
import hashlib
import json
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
ledger=json.loads((root/'docs/REQUIREMENTS.json').read_text())
p=root/ledger['specification']
topics=[(int(i),title) for i,title in re.findall(r'^## (\d+)\. (.+)$',p.read_text(),re.M)]
assert [t[0] for t in topics]==list(range(1,76))
assert [(r['id'],r['title']) for r in ledger['requirements']]==topics
assert hashlib.sha256(p.read_bytes()).hexdigest()==ledger['specification_sha256']
assert ledger['totals']==dict(Counter(r['status'] for r in ledger['requirements']))
assert all(r['status'] in ledger['state_legend'] for r in ledger['requirements'])
assert all(r['remaining'] for r in ledger['requirements'] if r['status']!='complete')
assert all(r['implemented_slice'] for r in ledger['requirements'] if r['status'] in ('partial','complete'))
print('Requirements ledger: 75/75 topics match the stamped official specification')

# Pin the original set asked for, independent of initiatives that were pending
# in the previous milestone and became partially implemented later.
target=ledger['completion_target']
ids=target['ids']
assert len(ids)==65 and len(set(ids))==65 and ids==sorted(ids)
assert hashlib.sha256(','.join(map(str,ids)).encode()).hexdigest()=='40cc6b6bb7b47023be3434717ad2f356fe7a9cbc009ce0c9d1207cff35f97e1e'
assert target['complete']==sum(row['id'] in ids and row['status']=='complete' for row in ledger['requirements'])
print(f"Original target: {target['complete']}/65 fully accepted")
for row in ledger['requirements']:
    if row['status'] != 'complete':
        continue
    # A status edit by itself cannot satisfy the release/tracking gate.
    assert row['remaining'] == ''
    assert isinstance(row.get('acceptance'), list) and row['acceptance']
    for criterion in row['acceptance']:
        assert isinstance(criterion.get('criterion'), str) and criterion['criterion'].strip()
        assert criterion.get('result') == 'pass'
        artifact = Path(criterion['evidence'])
        assert not artifact.is_absolute() and '..' not in artifact.parts
        assert (root/artifact).resolve().is_relative_to(root)
        assert (root/artifact).is_file()
