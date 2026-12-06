"""Replay unchanged source rows and inventory every accepted observation."""
import hashlib
import json
from collections import Counter, defaultdict

from common import CORPUS, HERE, digest, read_json, write_json
from mercy_v4.parser import cascade


def run():
    rows = [json.loads(line) for line in CORPUS.read_text(encoding='utf-8').splitlines() if line.strip()]
    canonical_hash = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    assert canonical_hash == read_json(CORPUS.parent / 'receipt.json')['corpus_sha256']
    inventory = defaultdict(list)
    counts = Counter()
    replay = []
    for index, row in enumerate(rows, 1):
        op = cascade.rule_predict({'text': row['text'], 'context': {}})
        replay.append({'row': index, 'source': row, 'operation': op})
        counts[(row['type'], op['op'])] += 1
        if op.get('op') == 'observe' and op.get('key') and op.get('value'):
            inventory[op['key']].append({'row': index, **row, 'operation': op})
    out = HERE / 'receipts'
    out.mkdir(exist_ok=True)
    (out / 'replay.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in replay), encoding='utf-8')
    write_json(HERE / 'inventory.json', [{'key': k, 'count': len(v), 'occurrences': v} for k, v in sorted(inventory.items())])
    summary = {'turns': len(rows), 'observations': sum(map(len, inventory.values())),
               'observation_keys': len(inventory), 'singleton_keys': sum(len(v) == 1 for v in inventory.values()),
               'operations_by_label': {kind: {op: n for (label, op), n in sorted(counts.items()) if label == kind}
                                       for kind in sorted({r['type'] for r in rows})},
               'corpus_file_sha256': digest(CORPUS), 'corpus_canonical_sha256': canonical_hash}
    write_json(out / 'baseline.json', summary)
    print(json.dumps(summary, indent=2))
    for key, occurrences in sorted(inventory.items()):
        print(key, '=>', ' | '.join(x['text'] for x in occurrences))


if __name__ == '__main__':
    run()
