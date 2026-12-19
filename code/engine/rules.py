"""Rule = a TOML file in engine/rules/. Its sha256 must be written in docs/rules_changelog.md BEFORE any run.

  load(name)                 -> Rule(name, path, sha256, data)
  registered(sha256)         -> True if the hash is found in the changelog (live file on the Mac, snapshot copy on the GPU machine)
  require(rule, out_dir)     -> raises RuleError unless: not a draft, registered, and out_dir (if it already holds results)
                                was produced with the same rule hash. Called by every runner before the first computation.

There is no flag that skips these checks.
"""
import hashlib
import json
try:
    import tomllib  # Python >= 3.11
except ImportError:  # Python 3.9-3.10: the tomli backport has the same API
    import tomli as tomllib
from dataclasses import dataclass
from pathlib import Path

from . import ENGINE

RULES = ENGINE / "rules"
CHANGELOG_LIVE = ENGINE.parent / "precovery" / "docs" / "rules_changelog.md"     # Mac
CHANGELOG_SNAPSHOT = RULES / "rules_changelog.snapshot.md"                        # copied by `engine.py seal`, used on the GPU machine
JOB_FILE = "job.json"


class RuleError(RuntimeError):
    pass


@dataclass(frozen=True)
class Rule:
    name: str
    path: Path
    sha256: str
    data: dict

    def __getitem__(self, k):
        return self.data[k]

    @property
    def draft(self):
        return bool(self.data.get("draft", False))


def load(name, rules_dir=None):
    p = Path(name)
    if not p.suffix:
        p = Path(rules_dir or RULES) / f"{name}.toml"
    raw = p.read_bytes()
    data = tomllib.loads(raw.decode("utf-8"))
    for k in ("name", "kind", "source"):
        if k not in data:
            raise RuleError(f"{p.name}: required key {k!r} is missing")
    if data["name"] != p.stem:
        raise RuleError(f"{p.name}: name inside the file is {data['name']!r}")
    return Rule(p.stem, p, hashlib.sha256(raw).hexdigest(), data)


def changelog_text(paths=None):
    """Text of the changelog: the live file if present (Mac), else the snapshot shipped with the engine (GPU machine)."""
    for p in (paths or (CHANGELOG_LIVE, CHANGELOG_SNAPSHOT)):
        if Path(p).exists():
            return Path(p).read_text(encoding="utf-8"), Path(p)
    raise RuleError("rules changelog not found (neither the live file nor the snapshot)")


def registered(sha256, paths=None):
    text, _ = changelog_text(paths)
    return sha256 in text


def require(rule, out_dir=None, paths=None):
    """Gate before any computation. Returns the job record (dict) to be stored with the results."""
    if rule.draft:
        raise RuleError(f"rule {rule.name} is a draft (draft = true): not allowed for a run")
    if not registered(rule.sha256, paths):
        raise RuleError(f"rule {rule.name} sha256 {rule.sha256} is not written in rules_changelog.md; write it there before the run")
    job = {"rule": rule.name, "rule_sha256": rule.sha256}
    if out_dir is not None:
        out_dir = Path(out_dir)
        jf = out_dir / JOB_FILE
        if jf.exists():
            old = json.loads(jf.read_text())
            if old.get("rule_sha256") != rule.sha256:
                raise RuleError(f"{out_dir} already holds results made with rule sha256 {old.get('rule_sha256')}; "
                                f"the present rule is {rule.sha256}. Use another output folder")
        elif out_dir.exists() and any(q.suffix == ".parquet" for q in out_dir.iterdir()):
            raise RuleError(f"{out_dir} holds result files but no {JOB_FILE}: origin unknown, refusing to add to them")
    return job


def write_job(out_dir, job):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jf = out_dir / JOB_FILE
    if not jf.exists():
        jf.write_text(json.dumps(job, indent=1, sort_keys=True))
    return jf
