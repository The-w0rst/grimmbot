"""Small per-persona shuffle bags for varied, non-repeating text."""
from collections import OrderedDict
import random


class ResponsePool:
    def __init__(self, max_pools=512):
        self._pools = OrderedDict()
        self.max_pools = max_pools

    def choose(self, key, values):
        options = tuple(dict.fromkeys(values))
        if not options:
            raise ValueError("Empty response pool")
        old, remaining, last = self._pools.pop(key, ((), [], None))
        if old != options or not remaining:
            remaining = list(options)
            random.shuffle(remaining)
            if len(remaining) > 1 and remaining[-1] == last:
                remaining[0], remaining[-1] = remaining[-1], remaining[0]
        result = remaining.pop()
        self._pools[key] = (options, remaining, result)
        while len(self._pools) > self.max_pools:
            self._pools.popitem(last=False)
        return result
