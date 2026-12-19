"""Provenance written with every result: hashes of code, rule and environment lock, device, versions."""
import hashlib
import platform
import sys
from pathlib import Path

from . import ENGINE, VERSION

CODE_DIRS = ("eng", "core", "targeted", "indep", "orbit", "store", "jobs")
SKIP = {"__pycache__", "out", "toolchain"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def md5_file(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


SNAPSHOT = "rules/rules_changelog.snapshot.md"      # copy of the changelog for the GPU machine: sealed, but not part of the code hash


def code_files(root=ENGINE, snapshot=False):
    """Sorted list of (posix relative path, sha256) of every code / rule file of the engine. Line endings are part of
    the bytes: the tree is copied to the GPU machine as is (scp), never through git autocrlf."""
    root = Path(root)
    out = []
    for rel in sorted((p.relative_to(root) for p in root.rglob("*")), key=lambda q: q.as_posix()):   # same order on Windows
        p = root / rel
        if not p.is_file() or SKIP & set(rel.parts) or p.name.startswith("."):
            continue
        top = rel.parts[0]
        if (top in CODE_DIRS + ("rules", "tests") or rel.name in ("engine.py",)) and p.suffix in (".py", ".toml", ".sha256", ".md", ".txt", ".csv", ".json"):
            if rel.name in ("SHA256SUMS.txt",) or (rel.as_posix() == SNAPSHOT and not snapshot):
                continue
            out.append((rel.as_posix(), sha256_file(p)))
    return out


def code_sha256(root=ENGINE):
    h = hashlib.sha256()
    for rel, s in code_files(root):
        h.update(f"{s}  {rel}\n".encode())
    return h.hexdigest()


def lock_sha256():
    for p in (ENGINE.parent / "env2026" / "requirements.lock", ENGINE / "requirements.lock"):
        if p.exists():
            return sha256_file(p)
    return None


def record(rule=None, device=None):
    import numpy
    rec = dict(engine=VERSION, code_sha256=code_sha256(), lock_sha256=lock_sha256(), python=sys.version.split()[0],
               numpy=numpy.__version__, platform=platform.platform(), machine=platform.machine(), host=platform.node())
    if rule is not None:
        rec.update(rule=rule.name, rule_sha256=rule.sha256)
    if device is not None:
        rec["device"] = str(device)
    return rec


def sealed_state(root=ENGINE):
    """'sealed' if the tree equals SHA256SUMS.txt, else 'UNSEALED (...)'."""
    f = Path(root) / "SHA256SUMS.txt"
    if not f.exists():
        return "UNSEALED (no SHA256SUMS.txt)"
    want = dict(line.rstrip("\n").split("  ", 1)[::-1] for line in f.read_text().splitlines())
    have = dict(code_files(root, snapshot=True))
    n = sum(1 for k in set(want) | set(have) if want.get(k) != have.get(k))
    return "sealed" if n == 0 else f"UNSEALED ({n} files differ from the last seal: work in progress, do not compare sums)"
