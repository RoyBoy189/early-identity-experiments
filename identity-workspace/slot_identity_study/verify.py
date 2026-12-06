"""Capture exit codes, timing and output; checks never alter source fixtures."""
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

from common import HERE, MERCY, ROOT, write_json

CHECKS = {
    'prototype': (ROOT, ['-m', 'pytest', '-q', str(HERE / 'test_study.py')]),
    'core': (MERCY, ['-m', 'pytest', '-q', 'tests/test_layer.py', 'tests/test_subject.py',
                     'tests/test_subject_grounding.py', 'tests/test_retract.py',
                     'tests/test_persistence.py', 'tests/test_session_persistence.py']),
    'evaluation': (ROOT, [str(HERE / 'evaluate.py')]),
    'lint': (ROOT, ['-m', 'ruff', 'check', str(HERE)]),
}


if __name__ == '__main__':
    name = sys.argv[1]
    sys.stdout.reconfigure(encoding='utf-8')
    cwd, args = CHECKS[name]
    started = time.perf_counter()
    for suffix in ('.txt', '_run.json'):
        previous = HERE / 'receipts' / (name + suffix)
        if previous.exists():
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
            (HERE / 'receipts' / (name + '_previous_' + stamp + suffix)).write_bytes(previous.read_bytes())
    result = subprocess.run([sys.executable, *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, check=False)
    (HERE / 'receipts' / f'{name}.txt').write_bytes(result.stdout)
    write_json(HERE / 'receipts' / f'{name}_run.json', {'command': [sys.executable, *args], 'cwd': str(cwd),
               'exit_code': result.returncode, 'seconds': time.perf_counter() - started})
    print(result.stdout.decode('utf-8', errors='replace'))
    raise SystemExit(result.returncode)
