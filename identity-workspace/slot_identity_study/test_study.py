import itertools
import json
from dataclasses import asdict

import pytest
from adapter import SlotAdapter
from common import HERE, digest, read_json
from mercy_v4.layer import BeliefLayer
from mercy_v4.persistence import to_dict
from resolver import Catalog, resolve_slot

ALIASES = ('favorite coffee shop', 'favorite coffee spot', 'favorite spot for coffee')


def catalog():
    return Catalog.from_dict(read_json(HERE / 'catalog.json'))


def snapshot(layer):
    return json.dumps(to_dict(layer.store, session={'last_belief_id': layer._last_belief_id}), sort_keys=True)


@pytest.mark.parametrize('write_key,correct_key,read_key', itertools.product(ALIASES, repeat=3))
def test_alias_lifecycle(write_key, correct_key, read_key, tmp_path):
    layer = BeliefLayer.genesis(about='user:alice')
    adapter = SlotAdapter(layer, catalog())
    adapter.tell(write_key, 'juniper')
    original = layer.store.active_for(ALIASES[0], 'user:alice')
    bid = original.bid
    evidence_before = original.truth.confidence
    adapter.tell(read_key, 'juniper')
    assert layer.store.active_for(ALIASES[0], 'user:alice').bid == bid
    assert original.truth.confidence > evidence_before
    assert original.confirmations == 2
    restored_evidence = (original.truth.frequency, original.truth.confidence)
    before = snapshot(layer)
    assert adapter.what_is(read_key)['result'] == 'juniper'
    assert adapter.why(read_key)['result']['confirmations'] == 2
    assert snapshot(layer) == before
    adapter.correct(correct_key, 'cedar')
    assert adapter.what_is(read_key)['result'] == 'cedar'
    state = tmp_path / 'disposable.json'
    layer.save(state)
    loaded = BeliefLayer.load(state, about='user:alice')
    assert snapshot(loaded) == snapshot(layer)
    restarted = SlotAdapter(loaded, catalog())
    assert restarted.what_is(read_key)['result'] == 'cedar'
    result = restarted.retract()
    assert bid in result['restored']
    revived = loaded.store.active_for(ALIASES[0], 'user:alice')
    assert revived.bid == bid and revived.value == 'juniper'
    assert (revived.truth.frequency, revived.truth.confidence) == restored_evidence
    assert restarted.retract() is None


@pytest.mark.parametrize('key', ['favorite coffee', 'favorite spot', 'favorite tea shop', 'favorite spot to study', '  Unfamiliar   Key  '])
def test_distinct_and_unknown_remain_usable(key):
    layer = BeliefLayer.genesis()
    adapter = SlotAdapter(layer, catalog())
    adapter.tell(ALIASES[0], 'juniper')
    result = adapter.tell(key, 'different')
    assert result['resolution']['outcome'] == 'passthrough'
    assert result['resolution']['resolved_key'] == key
    assert adapter.what_is(key)['result'] == 'different'
    assert adapter.what_is(ALIASES[0])['result'] == 'juniper'


def test_subject_isolation_and_retraction_handle():
    layer = BeliefLayer.genesis()
    adapter = SlotAdapter(layer, catalog())
    adapter.tell(ALIASES[0], 'juniper', subject='user:alice')
    adapter.tell(ALIASES[1], 'cedar', subject='user:bob')
    adapter.tell(ALIASES[2], 'willow', subject='self')
    before = snapshot(layer)
    for subject, value in [('user:alice', 'juniper'), ('user:bob', 'cedar'), ('self', 'willow')]:
        assert adapter.what_is(ALIASES[2], subject=subject)['result'] == value
        assert adapter.why(ALIASES[1], subject=subject)['result']['subject'] == subject
    assert snapshot(layer) == before
    assert adapter.retract()['subject'] == 'self'
    assert adapter.what_is(ALIASES[0], subject='user:alice')['result'] == 'juniper'


@pytest.mark.parametrize('strength,frequency,provenance', [('weak', .8, 'input'), ('confirmed', 1.0, 'taught'), ('correction', .9, 'input')])
def test_forwarding_matches_direct_layer(strength, frequency, provenance):
    left, right = BeliefLayer.genesis(), BeliefLayer.genesis()
    args = {'subject': 'user:someone', 'strength': strength, 'frequency': frequency, 'provenance': provenance}
    SlotAdapter(left, catalog()).tell(ALIASES[2], 'Mixed CASE value', **args)
    right.tell(ALIASES[0], 'Mixed CASE value', **args)
    assert snapshot(left) == snapshot(right)


@pytest.mark.parametrize('method', ['tell', 'correct', 'what_is', 'why'])
def test_context_required_never_calls_layer_or_changes_state(method):
    ambiguous = Catalog.from_dict({'version': 'test-context@1', 'rules': [
        {'id': 'context', 'target': None, 'aliases': ['that place'], 'reason': 'Missing referent.'}]})
    layer = BeliefLayer.genesis()
    layer.tell('untouched', 'original')
    before = snapshot(layer)
    adapter = SlotAdapter(layer, ambiguous)
    args = ('that place', 'new') if method in ('tell', 'correct') else ('that place',)
    result = getattr(adapter, method)(*args)
    assert result['status'] == 'clarification_needed'
    assert result['resolution']['resolved_key'] is None
    assert snapshot(layer) == before


def test_normalization_determinism_idempotence_and_rule_receipt():
    for key in [*ALIASES, '  Favorite   COFFEE spot ', 'Unknown  KEY']:
        one = resolve_slot(key, catalog())
        assert asdict(one) == asdict(resolve_slot(key, catalog()))
        assert resolve_slot(one.resolved_key, catalog()).resolved_key == one.resolved_key
        assert one.raw_key == key
    assert resolve_slot(ALIASES[1], catalog()).rule.id == 'coffee-venue'


def test_invalid_catalogs():
    valid = read_json(HERE / 'catalog.json')
    conflict = {'id': 'other', 'target': 'other', 'aliases': ['  FAVORITE coffee SPOT ', 'other'], 'reason': 'Conflict'}
    with pytest.raises(ValueError):
        Catalog.from_dict({**valid, 'rules': [*valid['rules'], conflict]})
    with pytest.raises(ValueError):
        Catalog.from_dict({'version': 'bad', 'rules': [{'id': 'chain', 'target': 'missing', 'aliases': ['x'], 'reason': 'bad'}]})
    with pytest.raises(ValueError):
        Catalog.from_dict({**valid, 'version': ''})


def test_freeze_and_complete_accounting():
    frozen = read_json(HERE / 'receipts/challenge_freeze.json')
    assert not frozen['resolver_exists'] and not frozen['adapter_exists']
    assert digest(HERE / 'challenge.json') == frozen['sha256']
    inventory, annotations = read_json(HERE / 'inventory.json'), read_json(HERE / 'annotations.json')
    baseline = read_json(HERE / 'receipts/baseline.json')
    assert {x['key'] for x in inventory} == {x['key'] for x in annotations['keys']}
    assert sum(x['count'] for x in inventory) == baseline['observations']
    assert sum(len(x['occurrence_review']) for x in annotations['keys']) == baseline['observations']
    assert sum(sum(v.values()) for v in baseline['operations_by_label'].values()) == baseline['turns']
    assert len((HERE / 'receipts/replay.jsonl').read_text(encoding='utf-8').splitlines()) == baseline['turns']


def test_annotated_distinctions_are_not_merged():
    groups = read_json(HERE / 'annotations.json')['groups']
    for group in groups:
        if group['relation'] == 'distinct':
            keys = [resolve_slot(key, catalog()).resolved_key for key in group['members']]
            assert len(keys) == len(set(keys)), group['id']
