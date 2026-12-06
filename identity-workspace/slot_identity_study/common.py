"""Study paths and reproducible UTF-8 artifact helpers."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MERCY = ROOT / 'mercy_model_v4'
CORPUS = MERCY / 'experiments/generator/out/cloud-corpus-v1/corpus.jsonl'
sys.path.insert(0, str(MERCY / 'src'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))
