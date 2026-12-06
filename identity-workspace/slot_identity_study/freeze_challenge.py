"""One-time challenge freeze. Run before resolver implementation; never overwrite."""
from datetime import datetime, timezone

from common import HERE, digest, write_json


def run():
    target = HERE / 'challenge.json'
    if target.exists():
        raise SystemExit('Challenge already frozen')
    cases = []
    groups = {
        'supported': ['favorite coffee shop', 'favorite coffee spot', 'favorite spot for coffee'],
        'unsupported_equivalent': ['preferred coffee venue', 'go-to cafe', 'favorite cafe'],
        'distinct': ['favorite coffee', 'favorite spot', 'favorite tea shop', 'favorite spot to study'],
    }
    for group, keys in groups.items():
        for key in keys:
            for prefix, suffix in [('Set my ', ' to Juniper.'), ('My ', ' is Juniper.')]:
                cases.append({'id': f'challenge-{len(cases)+1:02}', 'category': group,
                              'text': prefix + key + suffix, 'raw_key': key,
                              'expected_slot': 'favorite coffee shop' if group == 'supported' else key,
                              'expected_outcome': 'mapped' if group == 'supported' else 'passthrough',
                              'semantic_group': 'coffee_venue' if group != 'distinct' else key})
    write_json(target, {'labeling': 'Analyst-authored before implementation; not independent human validation.', 'cases': cases})
    write_json(HERE / 'receipts/challenge_freeze.json', {
        'utc': datetime.now(timezone.utc).isoformat(), 'sha256': digest(target), 'cases': len(cases),
        'resolver_exists': (HERE / 'resolver.py').exists(), 'adapter_exists': (HERE / 'adapter.py').exists()})
    print(f'Frozen {len(cases)} cases before implementation')


if __name__ == '__main__':
    run()
