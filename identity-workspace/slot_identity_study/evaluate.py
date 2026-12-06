"""Paired corpus replay and frozen challenge evaluation; no production writes."""
import hashlib
import json
from collections import Counter
from dataclasses import asdict

from adapter import SlotAdapter
from common import HERE, digest, read_json, write_json
from mercy_v4.layer import BeliefLayer
from mercy_v4.parser import cascade
from resolver import Catalog, resolve_slot


def run():
    assert digest(HERE / 'challenge.json') == read_json(HERE / 'receipts/challenge_freeze.json')['sha256']
    cat = Catalog.from_dict(read_json(HERE / 'catalog.json'))
    annotations = read_json(HERE / 'annotations.json')
    equivalences = [g for g in annotations['groups'] if g['relation'] == 'equivalent']
    # Labels are independent of resolver output; two reviewed equivalence groups only.
    semantic = {x['key']: x['key'] for x in annotations['keys']}
    for group in equivalences:
        semantic.update({key: group['id'] for key in group['members']})
    inventory = read_json(HERE / 'inventory.json')
    resolutions = {x['key']: resolve_slot(x['key'], cat) for x in inventory}
    keys = sorted(resolutions)
    false_pairs = [(a, b) for i, a in enumerate(keys) for b in keys[i+1:]
                   if resolutions[a].resolved_key == resolutions[b].resolved_key and semantic[a] != semantic[b]]
    group_metrics = [{'group': g['id'], 'literal_slots': len(g['members']),
                      'resolved_slots': len({resolutions[k].resolved_key for k in g['members']})}
                     for g in equivalences]
    layers = {arm: BeliefLayer.genesis(capacity=4096) for arm in ('literal', 'resolver')}
    adapter = SlotAdapter(layers['resolver'], cat)
    replay = [json.loads(line) for line in (HERE / 'receipts/replay.jsonl').read_text(encoding='utf-8').splitlines()]
    subjects = {persona: 'user:persona-' + hashlib.sha256(persona.encode()).hexdigest()[:16]
                for persona in sorted({x['source']['persona'] for x in replay})}
    paired = []
    for row in replay:
        op = row['operation']
        if op.get('op') != 'observe' or not op.get('key') or not op.get('value'):
            continue
        # Respect explicit assistant subject; all first-person personas remain separate.
        subject = 'self' if op.get('subject') == 'agent' else subjects[row['source']['persona']]
        # Parser None means no quantifier; the layer's unquantified default is 1.0.
        frequency = op.get('frequency')
        kwargs = {'subject': subject, 'strength': op['strength'], 'frequency': 1.0 if frequency is None else frequency, 'provenance': 'input'}
        literal = layers['literal'].tell(op['key'], op['value'], **kwargs)
        resolved = adapter.tell(op['key'], op['value'], **kwargs)
        paired.append({'row': row['row'], 'source': row['source'], 'operation': op, 'subject': subject,
                       'literal': literal, 'resolver': resolved})
    (HERE / 'receipts/paired.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in paired), encoding='utf-8')
    write_json(HERE / 'receipts/persona_subjects.json', subjects)
    challenge = []
    for case in read_json(HERE / 'challenge.json')['cases']:
        op = cascade.rule_predict({'text': case['text'], 'context': {}})
        direct = resolve_slot(case['raw_key'], cat)
        accepted = op.get('op') == 'observe'
        actual = resolve_slot(op['key'], cat) if accepted else None
        challenge.append({**case, 'parsed': op, 'direct_resolution': asdict(direct),
                          'contract_correct': direct.resolved_key == case['expected_slot'] and direct.outcome == case['expected_outcome'],
                          'parser_key_correct': accepted and op['key'] == case['raw_key'],
                          'end_to_end_slot_correct': actual is not None and actual.resolved_key == case['expected_slot'],
                          'semantic_coalesced': actual is not None and actual.resolved_key == 'favorite coffee shop'
                                                if case['semantic_group'] == 'coffee_venue' else None})
    write_json(HERE / 'receipts/challenge_results.json', challenge)
    concerns = Counter(reason for key in annotations['keys'] for row in key['occurrence_review'] for reason in row['concerns'])
    by_category = {}
    for category in sorted({c['category'] for c in challenge}):
        subset = [c for c in challenge if c['category'] == category]
        by_category[category] = {'n': len(subset), **{field: sum(c[field] for c in subset) for field in
            ('contract_correct', 'parser_key_correct', 'end_to_end_slot_correct')},
            'semantic_coalesced': sum(c['semantic_coalesced'] is True for c in subset)}
    summary = {'catalog_version': cat.version, 'catalog_sha256': digest(HERE / 'catalog.json'),
               'unique_key_outcomes': dict(Counter(r.outcome for r in resolutions.values())),
               'observation_outcomes': dict(Counter(resolutions[x['key']].outcome for x in inventory for _ in x['occurrences'])),
               'false_merge_pairs': false_pairs, 'reviewed_equivalence_groups': group_metrics,
               'correct_approved_mappings': sum(resolutions[k].resolved_key == 'favorite coffee shop' for k in ('favorite coffee shop', 'favorite coffee spot', 'favorite spot for coffee')),
               'raw_slots': len(keys), 'resolved_slots': len({r.resolved_key for r in resolutions.values()}),
               'paired_observations': len(paired), 'persona_count': len(subjects),
               'stored_subject_key_pairs': {arm: len({(b.subject, b.key) for b in layer.store.by_id.values() if b.subject != 'self'}) for arm, layer in layers.items()},
               'semantic_review_concerns': dict(concerns),
               'flagged_observations': sum(bool(r['concerns']) for k in annotations['keys'] for r in k['occurrence_review']),
               'challenge_by_category': by_category}
    write_json(HERE / 'receipts/evaluation.json', summary)
    acceptance = {'zero_false_merges_under_conservative_labels': not false_pairs,
                  'all_direct_challenge_contracts': all(c['contract_correct'] for c in challenge),
                  'all_supported_challenge_slots': all(c['end_to_end_slot_correct'] for c in challenge if c['category'] == 'supported'),
                  'paired_accounting': len(paired) == read_json(HERE / 'receipts/baseline.json')['observations']}
    write_json(HERE / 'receipts/evaluation_acceptance.json', acceptance)
    print(json.dumps(summary, indent=2))
    if not all(acceptance.values()):
        raise SystemExit('Evaluation acceptance failed; see receipts/evaluation_acceptance.json')


if __name__ == '__main__':
    run()
