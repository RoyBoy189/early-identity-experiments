"""Pure explicit slot mapping. No fuzzy matching or belief access."""
from dataclasses import dataclass
from types import MappingProxyType


def normalize(key):
    return ' '.join(key.lower().split())


@dataclass(frozen=True)
class Rule:
    id: str
    target: str | None
    reason: str


@dataclass(frozen=True)
class Resolution:
    raw_key: str
    resolved_key: str | None
    outcome: str
    rule: Rule | None
    catalog_version: str


@dataclass(frozen=True)
class Catalog:
    version: str
    aliases: object

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data.get('version'), str) or not data['version'].strip():
            raise ValueError('Catalog version is required')
        aliases, ids = {}, set()
        for entry in data['rules']:
            rid, target = entry['id'], entry['target']
            if rid in ids or not isinstance(rid, str) or not rid:
                raise ValueError('Rule IDs must be unique nonempty strings')
            ids.add(rid)
            if target is not None and (not isinstance(target, str) or not target.strip()):
                raise ValueError('Target must be nonempty or null (context required)')
            rule = Rule(rid, target, entry['reason'])
            if not entry['aliases']:
                raise ValueError('Rule needs aliases')
            for raw in entry['aliases']:
                if not isinstance(raw, str) or not normalize(raw):
                    raise ValueError('Aliases must be nonempty strings')
                key = normalize(raw)
                if key in aliases and aliases[key] != rule:
                    raise ValueError(f'Conflicting alias: {raw}')
                aliases[key] = rule
        # Canonical output must remain canonical on a second resolution.
        for rule in aliases.values():
            if rule.target is not None:
                again = aliases.get(normalize(rule.target))
                if again is None or again.target != rule.target:
                    raise ValueError('Each target must resolve to itself; chains are forbidden')
        return cls(data['version'], MappingProxyType(aliases))


def resolve_slot(raw_key: str, catalog: Catalog) -> Resolution:
    if not isinstance(raw_key, str) or not raw_key.strip():
        raise ValueError('Slot key must be a nonempty string')
    rule = catalog.aliases.get(normalize(raw_key))
    if rule is None:
        return Resolution(raw_key, raw_key, 'passthrough', None, catalog.version)
    return Resolution(raw_key, rule.target, 'unresolved' if rule.target is None else 'mapped',
                      rule, catalog.version)
