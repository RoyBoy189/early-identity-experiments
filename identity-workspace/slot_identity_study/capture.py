"""Capture provenance and detect drift; never changes foreign files."""
import argparse
import platform
import subprocess
from datetime import datetime, timezone

from common import CORPUS, HERE, MERCY, ROOT, digest, read_json, write_json


def snapshot():
    paths = {CORPUS, CORPUS.parent / 'receipt.json', ROOT / 'mercy_speaker/speaker.py'}
    for folder in ('src', 'tests', 'docs', 'parser_corpus', 'experiments/generator'):
        paths.update(p for p in (MERCY / folder).rglob('*')
                     if p.is_file() and p.suffix in ('.py', '.md', '.json', '.jsonl')
                     and '__pycache__' not in p.parts and 'out' not in p.parts)
    repos = {}
    for name, cwd in [('root', ROOT), ('mercy', MERCY)]:
        repos[name] = {key: subprocess.check_output(['git', *args], cwd=cwd, text=True)
                       for key, args in [('commit', ['rev-parse', 'HEAD']),
                                         ('status', ['status', '--short'])]}
    return {'utc': datetime.now(timezone.utc).isoformat(), 'python': platform.python_version(),
            'repos': repos, 'parser': 'cascade.rule_predict; empty context; source hashes below',
            'hashes': {str(p.relative_to(ROOT)).replace('\\', '/'): digest(p) for p in sorted(paths)}}


if __name__ == '__main__':
    stage = argparse.ArgumentParser()
    stage.add_argument('stage', choices=['before', 'after'])
    args = stage.parse_args()
    target = HERE / 'receipts' / (args.stage + '.json')
    if args.stage == 'before' and target.exists():
        raise SystemExit('Refusing to overwrite original baseline')
    current = snapshot()
    write_json(target, current)
    if args.stage == 'after':
        old = read_json(HERE / 'receipts/before.json')['hashes']
        now = current['hashes']
        write_json(HERE / 'receipts/preservation.json', {
            'checked_files': len(old), 'changed': [p for p in old if now.get(p) != old[p]],
            'added': sorted(set(now) - set(old)), 'scope': 'Manifest paths only; foreign drift is not reverted.'})
    print(f'{args.stage}: {len(current["hashes"])} hashes recorded')
