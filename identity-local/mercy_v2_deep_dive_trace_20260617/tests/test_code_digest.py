"""Code-digest children — deterministic chunking guarantees (no LLM).

The digest text is LLM-driven and not asserted. What IS deterministic and load-bearing
is asserted: file collection skips junk/binaries/oversize, chunking is deterministic and
respects the byte cap, and the digest flow degrades gracefully on a bad path / stubbed model.

Run:  python tests/test_code_digest.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_code_digest as mcd  # noqa: E402


def _mk(root, rel, content):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(content)


def run():
    checks = {}
    root = tempfile.mkdtemp(prefix="digest_")
    _mk(root, "a.py", "print('a')\n" * 50)
    _mk(root, "pkg/b.py", "def b(): pass\n" * 50)
    _mk(root, "pkg/c.js", "const c = 1;\n" * 50)
    _mk(root, "node_modules/junk.js", "x\n" * 1000)        # skipped dir
    _mk(root, ".git/config", "[core]\n")                   # skipped dir
    _mk(root, "data.bin", "x")                             # non-code ext -> skipped
    _mk(root, "big.py", "y\n" * 80000)                     # oversize -> skipped

    files = mcd.collect_files(root)
    rels = {f["rel"].replace("\\", "/") for f in files}
    checks["collects_code_files"] = {"a.py", "pkg/b.py", "pkg/c.js"} <= rels
    checks["skips_junk_dirs"] = not any("node_modules" in r or ".git" in r for r in rels)
    checks["skips_noncode_and_oversize"] = "data.bin" not in rels and "big.py" not in rels

    # deterministic: same input -> same chunking
    c1 = mcd.chunk_files(files)
    c2 = mcd.chunk_files(files)
    checks["chunking_deterministic"] = [c["files"] for c in c1] == [c["files"] for c in c2]
    checks["chunks_nonempty"] = len(c1) >= 1 and all(c["files"] for c in c1)

    # byte cap respected (no chunk's summed file sizes wildly exceed the cap when splittable)
    sizes = {f["rel"]: f["size"] for f in files}
    over = [c for c in c1 if len(c["files"]) > 1 and sum(sizes[r] for r in c["files"]) > mcd.MAX_CHUNK_BYTES]
    checks["respects_byte_cap"] = not over

    # digest_chunk with a stub model -> structured result, no real LLM
    stub = lambda system, user, model=None: '{"digest": "does X", "key_items": ["a.py — entry"]}'
    d = mcd.digest_chunk(c1[0], chat_fn=stub)
    checks["digest_structured"] = d["digest"] == "does X" and d["key_items"] == ["a.py — entry"] and bool(d["files"])

    # bad path degrades gracefully
    bad = mcd.digest_codebase(os.path.join(root, "nope"), chat_fn=stub)
    checks["bad_path_graceful"] = "error" in bad and bad["digests"] == []

    # full digest over the temp repo with stub -> digests for each chunk
    full = mcd.digest_codebase(root, chat_fn=stub)
    checks["full_digest_runs"] = full["file_count"] >= 3 and full["digested"] == len(c1) and all("digest" in x for x in full["digests"])

    # a single file larger than MAX_CHUNK_BYTES is still included, but clipped so the
    # actual digest payload respects the hard cap.
    marker = "TAIL_MARKER_SHOULD_BE_CLIPPED"
    _mk(root, "medium.py", ("a" * (mcd.MAX_CHUNK_BYTES + 200)) + marker)
    medium = next(f for f in mcd.collect_files(root) if f["rel"].replace("\\", "/") == "medium.py")
    medium_chunk = mcd.chunk_files([medium])[0]
    checks["single_large_file_budget_capped"] = medium_chunk["_digest_bytes"] <= mcd.MAX_CHUNK_BYTES
    seen = {}

    def stub_cap(system, user, model=None):
        seen["user"] = user
        return '{"digest": "clipped", "key_items": []}'

    mcd.digest_chunk(medium_chunk, chat_fn=stub_cap)
    checks["single_large_file_clipped_in_prompt"] = marker not in seen.get("user", "")

    return checks


def main():
    checks = run()
    print("Code-digest children — deterministic chunking + graceful failure\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "chunking sound; junk skipped; degrades gracefully" if ok else "FAILURE")
    return 0 if ok else 1


def test_code_digest():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"code digest broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
