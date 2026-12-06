"""Experimental boundary only; Agent/Speaker and persistence are unchanged."""
from dataclasses import asdict

from resolver import resolve_slot


class SlotAdapter:
    def __init__(self, layer, catalog):
        self.layer, self.catalog = layer, catalog

    def _call(self, method, key, *args, **kwargs):
        resolution = resolve_slot(key, self.catalog)
        receipt = {'resolution': asdict(resolution), 'method': method}
        if resolution.outcome == 'unresolved':
            return {**receipt, 'status': 'clarification_needed', 'result': None}
        result = getattr(self.layer, method)(resolution.resolved_key, *args, **kwargs)
        return {**receipt, 'status': 'ok', 'result': result}

    def tell(self, key, value, *, subject=None, strength='confirmed', frequency=1.0, provenance='input'):
        return self._call('tell', key, value, subject=subject, strength=strength,
                          frequency=frequency, provenance=provenance)

    def correct(self, key, value, *, subject=None, frequency=1.0, provenance='input'):
        return self.tell(key, value, subject=subject, strength='correction',
                         frequency=frequency, provenance=provenance)

    def what_is(self, key, *, subject=None):
        return self._call('what_is', key, subject=subject)

    def why(self, key, *, subject=None):
        return self._call('why', key, subject=subject)

    def retract(self):
        return self.layer.retract()
