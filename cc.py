#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Vendor, install and drift-check Claude Code and Codex skills.

  vendor [name ...]   fetch upstream into skills/, record sha, copy licenses
  install [--target claude|codex|antigravity|all]   copy instructions, skills and settings
  check [--daily]     report upstream and local drift, change nothing

Nothing is symlinked and nothing auto-applies. Windows, WSL and Linux take
the same path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
SOURCES = REPO / "sources.tsv"
SUPPORT_SOURCES = REPO / "support-sources.tsv"
SKILLS = REPO / "skills"
RULES = REPO / "rules"
PATCHES = REPO / "patches"
CACHE = REPO / ".cache"
LICENSES = REPO / "licenses"
NOTICE = REPO / "NOTICE.md"

TARGETS = ("claude", "codex", "antigravity")
HEADER = "# canonical\trepo\tpath\tref\tsha\tcontent"
MANIFEST_NAME = ".claude-config-manifest.json"
MANIFESTS = {"claude": MANIFEST_NAME, "codex": ".codex-config-manifest.json",
             "antigravity": ".antigravity-config-manifest.json"}
STAMP_NAME = ".claude-config-stamp"
STAMPS = {"claude": STAMP_NAME, "codex": ".codex-config-stamp",
          "antigravity": ".antigravity-config-stamp"}
CONFIG_ENVS = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "antigravity": "ANTIGRAVITY_CONFIG_DIR"}
DEFAULT_CONFIG_DIRS = {"claude": (".claude",), "codex": (".codex",), "antigravity": (".gemini", "config")}
LICENSE_NAMES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")
COPYRIGHT = re.compile(r"^[ \t]*(Copyright\b.*?)[ \t]*$", re.MULTILINE)


def today() -> str:
    return time.strftime("%Y-%m-%d")


def config_dir(target: str = "claude") -> Path:
    env = os.environ.get(CONFIG_ENVS[target])
    return Path(env).expanduser().resolve() if env else Path.home().joinpath(*DEFAULT_CONFIG_DIRS[target])


def install_roots(target: str) -> dict[str, Path]:
    cfg = config_dir(target)
    if target == "claude":
        return {"config": cfg}
    if target == "antigravity":
        return {"plugin": cfg / "plugins" / "claude-config"}
    skills = os.environ.get("CODEX_SKILLS_DIR")
    return {"config": cfg, "skills": Path(skills).expanduser().resolve() if skills
            else Path.home() / ".agents" / "skills"}


@dataclass
class Source:
    name: str
    repo: str
    path: str
    ref: str
    sha: str
    content: str

    @property
    def pinned(self) -> bool:
        return self.sha != "-"


def read_sources(path: Path = SOURCES) -> list[Source]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        out.append(Source(*line.split("\t")))
    return out


def write_sources(sources: list[Source], path: Path = SOURCES) -> None:
    rows = [HEADER]
    rows += ["\t".join([s.name, s.repo, s.path, s.ref, s.sha, s.content]) for s in sources]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def run(cmd: list[str], cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()


def tree_hash(root: Path) -> str:
    """Stable hash of a directory's contents, independent of mtimes."""
    if root.is_file():
        return hashlib.sha256(root.read_bytes()).hexdigest()[:16]
    h = hashlib.sha256()
    # Sorted as strings: WindowsPath orders case-insensitively, PosixPath does
    # not, and the two orders hash the same bytes to different digests.
    files = {f.relative_to(root).as_posix(): f for f in root.rglob("*") if f.is_file()}
    for rel in sorted(files):
        h.update(rel.encode())
        h.update(b"\0")
        h.update(files[rel].read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:16]


# A checkout that translates line endings would leave tree_hash, and with it
# the content column of sources.tsv, disagreeing between Windows and Linux.
CLONE_CONFIG = ("core.autocrlf=false", "core.eol=lf")


def wipe(path: Path) -> None:
    """git leaves its pack files read-only, which Windows reads as undeletable."""
    for f in path.rglob("*"):
        if f.is_file():
            f.chmod(stat.S_IWRITE | stat.S_IREAD)
    shutil.rmtree(path)


def verbatim(dest: Path) -> bool:
    """Was this cached clone taken with the line endings upstream has?"""
    try:
        have = run(["git", "-C", str(dest), "config", "--local", "--list"]).splitlines()
    except RuntimeError:
        return False
    return all(c in have for c in CLONE_CONFIG)


def cache_path(repo: str, ref: str | None = None) -> Path:
    """Vendoring keys its clone by repo. A source keys its own by repo and ref, so two refs of one repo,
    or a source on a vendored repo, never move each other's checkout."""
    if ref is None:
        return CACHE / hashlib.sha256(repo.encode()).hexdigest()[:12]
    return CACHE / "sources" / hashlib.sha256(f"{repo}\n{ref}".encode()).hexdigest()[:12]


def clone(repo: str, ref: str, dest: Path | None = None) -> Path:
    """Shallow clone into the cache, or update an existing one."""
    dest = cache_path(repo) if dest is None else dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Setting the config leaves a checkout made before it untouched, endings
    # and all, so such a cache has to go.
    if dest.exists() and not verbatim(dest):
        wipe(dest)
    if dest.exists():
        run(["git", "-C", str(dest), "fetch", "--depth", "1", "--quiet", "origin", ref])
        run(["git", "-C", str(dest), "checkout", "--quiet", "--force", "FETCH_HEAD"])
    else:
        config = [arg for c in CLONE_CONFIG for arg in ("--config", c)]
        branch = [] if ref == "HEAD" else ["--branch", ref]
        run(["git", "clone", *config, "--depth", "1", *branch, "--quiet", repo, str(dest)])
    return dest


def remote_sha(repo: str, ref: str) -> str:
    """Commit at one exact ref. A bare name also matches ls-remote at slash
    boundaries, so refs/heads/<something>/main answers to `main` too."""
    out = run(["git", "ls-remote", repo, ref])
    by_name = {}
    for line in out.splitlines():
        sha, _, name = line.partition("\t")
        by_name[name] = sha
    # An annotated tag's own sha is not the commit clone would check out.
    for name in (f"refs/tags/{ref}^{{}}", f"refs/heads/{ref}", f"refs/tags/{ref}", ref):
        if name in by_name:
            return by_name[name]
    return ""


def rename_map(sources: list[Source]) -> dict[str, str]:
    """superpowers:<upstream-dir> -> our bare canonical name."""
    return {f"superpowers:{Path(s.path).name}": s.name for s in sources}


def rewrite_refs(root: Path, mapping: dict[str, str], upstream: str, canonical: str) -> int:
    """Point cross-references at our canonical names. Returns files touched."""
    touched = 0
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = text
        for old, repl in mapping.items():
            new = new.replace(old, repl)
        if f.name == "SKILL.md" and upstream != canonical:
            new = new.replace(f"name: {upstream}", f"name: {canonical}", 1)
        if new != text:
            f.write_text(new, encoding="utf-8")
            touched += 1
    return touched


# rewrite_refs has already renamed every superpowers: ref we vendored, so a
# surviving prefix is itself the evidence. Refs that name a skill bare need
# looking up instead.
PREFIXED_REF = re.compile(r"superpowers:[a-z0-9-]+")
NAMED_REF = (
    re.compile(r'Skill tool with "([a-z0-9-]+)"'),
    re.compile(r'load and follow the skill "([a-z0-9-]+)"', re.IGNORECASE),
    # A slash ref needs a hyphen to be a skill name rather than `/tmp`.
    re.compile(r"`/([a-z0-9-]+-[a-z0-9-]+)`"),
)


def find_dangling(root: Path, canonical: set[str]) -> set[str]:
    """Refs to skills we did not vendor, left pointing at nothing."""
    found = set()
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found |= set(PREFIXED_REF.findall(text))
        for pattern in NAMED_REF:
            found |= {n for n in pattern.findall(text) if n not in canonical}
    return found


def apply_patch(name: str, dest: Path, layer: str = "content") -> str:
    patch = PATCHES / layer / f"{name}.patch"
    if not patch.exists():
        return ""
    # git apply matches context byte for byte and the skill it is patching
    # carries upstream's line endings, so a patch checked out with CRLF has
    # to be fed back as LF.
    tmp = Path(tempfile.mkdtemp()) / patch.name
    tmp.write_bytes(patch.read_bytes().replace(b"\r\n", b"\n"))
    try:
        run(["git", "apply", "--check", str(tmp)], cwd=dest)
        run(["git", "apply", str(tmp)], cwd=dest)
        return "patched"
    except RuntimeError as e:
        raise RuntimeError(f"{patch}: PATCH FAILED\n{e}") from e
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)


def repo_slug(repo: str) -> str:
    """https://github.com/obra/superpowers.git -> obra-superpowers"""
    parts = repo.rstrip("/").removesuffix(".git").split("/")
    return "-".join(parts[-2:])


def copy_license(repo_dir: Path, repo: str) -> str:
    """Upstream's own license file, copied verbatim. MIT and its relatives
    require the notice to travel with the copy, so it ships here too."""
    for name in LICENSE_NAMES:
        src = repo_dir / name
        if src.is_file():
            LICENSES.mkdir(exist_ok=True)
            dest = LICENSES / f"{repo_slug(repo)}.txt"
            shutil.copyfile(src, dest)
            return dest.name
    return ""


def render_notice(sources: list[Source]) -> bytes:
    """Attribution built from sources.tsv and the license texts on disk, so a
    new source cannot ship unattributed."""
    groups: dict[str, list[Source]] = {}
    for s in sources + read_sources(SUPPORT_SOURCES):
        groups.setdefault(s.repo, []).append(s)

    rows, notes = [], []
    for repo, group in sorted(groups.items()):
        slug = repo_slug(repo)
        path = LICENSES / f"{slug}.txt"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        # The first non-empty line of an MIT or Apache file names the license.
        title = next((l.strip() for l in text.splitlines() if l.strip()), "")
        holders = "; ".join(COPYRIGHT.findall(text)) or "see the license file"
        names = ", ".join(f"`{s.name}`" for s in sorted(group, key=lambda s: s.name))
        link = f"[{title}](licenses/{slug}.txt)" if text else f"**missing** licenses/{slug}.txt"
        rows.append(f"| {names} | <{repo.removesuffix('.git')}> | {holders} | {link} |")
        note = LICENSES / f"{slug}.note.md"
        if note.exists():
            notes.append(note.read_text(encoding="utf-8").strip())

    body = [
        "# NOTICE",
        "",
        "`cc.py vendor` writes this file from `sources.tsv`, `support-sources.tsv`,",
        "and the license texts under `licenses/`. Edits here are overwritten.",
        "",
        "Most skills under `skills/` come from the repositories below. Each",
        "upstream license is reproduced verbatim in `licenses/` and covers the",
        "skills named beside it. Everything else, `cc.py`, `instructions/`, and any",
        "skill with no row here, is covered by `LICENSE`.",
        "",
        "| Skills | Upstream | Copyright | License |",
        "| --- | --- | --- | --- |",
        *rows,
    ]
    for note in notes:
        body += ["", note]
    return ("\n".join(body) + "\n").encode("utf-8")


def same_text(a: bytes, b: bytes) -> bool:
    """Generated text against text on disk. git rewrites line endings on
    checkout where core.autocrlf is on, so they carry no information."""
    return a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")


def cmd_vendor(args) -> int:
    sources = read_sources()
    support = read_sources(SUPPORT_SOURCES)
    wanted = set(args.names) if args.names else {s.name for s in sources}
    unknown = wanted - {s.name for s in sources}
    if unknown:
        raise RuntimeError("unknown skills: " + ", ".join(sorted(unknown)))
    mapping = rename_map(sources)
    canonical = {s.name for s in sources}
    changed = False
    licensed: dict[str, Path] = {}
    prepared = []
    clones = {}

    def checkout(repo: str, ref: str) -> Path:
        key = (repo, ref)
        if key not in clones:
            clones[key] = clone(repo, ref)
        return clones[key]

    # Validate the entire batch before replacing any shared skill or pin.
    with tempfile.TemporaryDirectory() as tmp:
        for source in sources:
            if source.name not in wanted:
                continue
            repo_dir = checkout(source.repo, source.ref)
            licensed[source.repo] = repo_dir
            src = repo_dir / source.path
            if not src.is_dir():
                raise RuntimeError(f"{source.name}: missing upstream path {source.path}")
            sha = run(["git", "-C", str(repo_dir), "rev-parse", "HEAD"])
            pristine = tree_hash(src)
            stage = Path(tmp) / "shared" / source.name
            shutil.copytree(src, stage)
            for asset in support:
                owner, _, rel = asset.name.partition("/")
                if owner != source.name:
                    continue
                asset_repo = checkout(asset.repo, asset.ref)
                licensed[asset.repo] = asset_repo
                asset_src = asset_repo / asset.path
                if not asset_src.is_file():
                    raise RuntimeError(f"missing support file: {asset.path}")
                asset_dest = safe_path(stage, rel)
                asset_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(asset_src, asset_dest)
                asset_sha = run(["git", "-C", str(asset_repo), "rev-parse", "HEAD"])
                asset_hash = tree_hash(asset_src)
                changed |= (asset.sha, asset.content) != (asset_sha, asset_hash)
                asset.sha, asset.content = asset_sha, asset_hash
            touched = rewrite_refs(stage, mapping, Path(source.path).name, source.name)
            layers = []
            for layer in ("content", "compat/shared"):
                if apply_patch(source.name, stage, layer):
                    layers.append(layer)
            for target in TARGETS:
                rendered = Path(tmp) / target / source.name
                shutil.copytree(stage, rendered)
                apply_patch(source.name, rendered, f"compat/{target}")
            dangling = find_dangling(stage, canonical)
            changed |= (source.sha, source.content) != (sha, pristine)
            source.sha, source.content = sha, pristine
            bits = [sha[:12]]
            if touched:
                bits.append(f"{touched} file(s) rewritten")
            bits.extend(layers)
            if dangling:
                bits.append("DANGLING -> " + ", ".join(sorted(dangling)))
            prepared.append((source.name, stage, ", ".join(bits)))

        for repo, repo_dir in licensed.items():
            if not any((repo_dir / name).is_file() for name in LICENSE_NAMES):
                raise RuntimeError(f"no license file in {repo}")
        for repo, repo_dir in licensed.items():
            copy_license(repo_dir, repo)
        SKILLS.mkdir(exist_ok=True)
        for name, stage, message in prepared:
            dest = SKILLS / name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(stage, dest)
            print(f"  {name:<32} {message}")

    write_sources(sources)
    write_sources(support, SUPPORT_SOURCES)
    notice = render_notice(sources)
    if not NOTICE.exists() or not same_text(NOTICE.read_bytes(), notice):
        NOTICE.write_bytes(notice)
        print("NOTICE.md updated")
    print("source pins updated" if changed else "no upstream changes")
    return 0


REVIEWERS = ("copilot", "subagent", "claude", "codex")
# Claude hooks in settings.json that install only where [hooks] turns them on, by name and the event they run on.
OPT_IN_HOOKS = {"usage_limit_continue": "StopFailure"}


# The task kinds a policy sets. instructions/models.md describes each one.
TASKS = ("explore", "audit", "implement", "review", "design", "judgment")
# Effort levels each runtime documents. Claude Code's Agent call takes only these model aliases.
EFFORTS = {"claude": ("low", "medium", "high", "xhigh", "max"),
           "codex": ("low", "medium", "high", "xhigh", "max", "ultra")}
CLAUDE_MODELS = ("opus", "sonnet", "haiku", "fable")
# Codex's model ids differ between accounts, so its built-ins use `default`: the model in Codex's own config.
BUILT_IN_MODELS: dict[str, dict] = {
    "claude": {
        "min_effort": "medium", "max_effort": "xhigh",
        "limits": {"haiku": {"max_effort": "medium"}},
        "tasks": {
            "explore": {"default": "haiku@medium", "allowed": ["sonnet@medium"]},
            "audit": {"default": "sonnet@medium", "allowed": ["haiku@medium", "sonnet@high", "opus@medium"]},
            "implement": {"default": "sonnet@medium",
                          "allowed": ["haiku@medium", "sonnet@high", "opus@medium", "opus@high"]},
            "review": {"default": "sonnet@medium", "allowed": ["haiku@medium", "sonnet@high", "opus@high"]},
            "design": {"default": "opus@medium", "allowed": ["opus@high", "opus@xhigh"], "models": ["opus"]},
            "judgment": {"default": "opus@medium", "allowed": ["opus@high", "opus@xhigh"], "models": ["opus"]},
        },
    },
    "codex": {
        "min_effort": "medium", "max_effort": "xhigh",
        "limits": {},
        "tasks": {
            "explore": {"default": "default@medium", "allowed": []},
            "audit": {"default": "default@medium", "allowed": ["default@high"]},
            "implement": {"default": "default@medium", "allowed": ["default@high", "default@xhigh"]},
            "review": {"default": "default@medium", "allowed": ["default@high"]},
            "design": {"default": "default@high", "allowed": ["default@xhigh"]},
            "judgment": {"default": "default@high", "allowed": ["default@xhigh"]},
        },
    },
}


def machine_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base).expanduser() if base else Path.home() / ".config") / "claude-config" / "config.toml"


def selection(value, path: Path, key: str) -> list[str] | str:
    if value == "all" or (isinstance(value, list) and all(isinstance(v, str) for v in value)):
        return value
    raise ValueError(f"{path}: {key} is \"all\" or a list of names")


def model_policy(models: dict, path: Path) -> dict:
    """The built-in policy with this machine's [models] laid over it. A task kind replaces its built-in entry
    except for a built-in models list, a model's limits replace its built-in limits, and min_effort and max_effort bound every effort.
    Every choice must fit the bounds, its model's limits, and its task's models when the task names them."""
    if not isinstance(models, dict) or set(models) - set(EFFORTS):
        raise ValueError(f"{path}: [models] takes {' and '.join(EFFORTS)} tables")
    policy = {}
    for runtime, built_in in BUILT_IN_MODELS.items():
        given = models.get(runtime, {})
        if not isinstance(given, dict) or set(given) - {"min_effort", "max_effort", "limits", "tasks"} \
                or not all(isinstance(given.get(k, {}), dict) for k in ("limits", "tasks")):
            raise ValueError(f"{path}: [models.{runtime}] takes min_effort, max_effort, limits and tasks")
        levels = EFFORTS[runtime]
        rank = levels.index

        def bounds(where: str, bound: dict) -> None:
            if any(v not in levels for v in bound.values()) \
                    or rank(bound.get("min_effort", levels[0])) > rank(bound.get("max_effort", levels[-1])):
                raise ValueError(f"{path}: {where} takes min_effort and max_effort, in order, from {', '.join(levels)}")

        floor = {k: given.get(k, built_in[k]) for k in ("min_effort", "max_effort")}
        bounds(f"[models.{runtime}]", floor)
        limits = {**built_in["limits"], **given.get("limits", {})}
        def known(model: str, where: str) -> None:
            # A misspelled Claude model would match no choice and silently never apply.
            if runtime == "claude" and model not in CLAUDE_MODELS:
                raise ValueError(f"{path}: {where} names {model!r}, not one of {', '.join(CLAUDE_MODELS)}")

        for model, bound in limits.items():
            known(model, f"models.{runtime}.limits")
            if not isinstance(bound, dict) or set(bound) - {"min_effort", "max_effort"}:
                raise ValueError(f"{path}: models.{runtime}.limits.{model} takes min_effort and max_effort")
            bounds(f"models.{runtime}.limits.{model}", bound)
        tasks = {**built_in["tasks"], **given.get("tasks", {})}
        for kind, task in tasks.items():
            where = f"{path}: models.{runtime}.tasks.{kind}"
            if kind not in TASKS:
                raise ValueError(f"{where} is not a task kind; the kinds are {', '.join(TASKS)}")
            if not isinstance(task, dict) or "default" not in task or set(task) - {"default", "allowed", "models"} \
                    or not all(isinstance(task.get(k, []), list) for k in ("allowed", "models")):
                raise ValueError(f"{where} needs default, and may set allowed and models, each a list")
            # A built-in models list stays unless the config sets its own: it keeps judgment and design on
            # strong models when the config only changes their default.
            kept = {"models": built_in["tasks"][kind]["models"]} if "models" in built_in["tasks"].get(kind, {}) else {}
            task = {"allowed": [], **kept, **task}
            tasks[kind] = task
            for model in task.get("models", []):
                known(model, f"models.{runtime}.tasks.{kind}.models")
            for choice in [task["default"], *task["allowed"]]:
                model, _, effort = choice.partition("@") if isinstance(choice, str) else ("", "", "")
                if not model or effort not in levels or (runtime == "claude" and model not in CLAUDE_MODELS):
                    hint = f"model one of {', '.join(CLAUDE_MODELS)}" if runtime == "claude" else "a model id or default"
                    raise ValueError(f"{where}: {choice!r} is not model@effort, with {hint} "
                                     f"and effort one of {', '.join(levels)}")
                if "models" in task and model not in task["models"]:
                    raise ValueError(f"{where}: {choice} uses {model}, and {kind} takes only {', '.join(task['models'])}")
                for scope, bound in ((f"models.{runtime}", floor), (f"the {model} limit", limits.get(model, {}))):
                    if "min_effort" in bound and rank(effort) < rank(bound["min_effort"]):
                        raise ValueError(f"{where}: {choice} is below {scope} min_effort = {bound['min_effort']}")
                    if "max_effort" in bound and rank(effort) > rank(bound["max_effort"]):
                        raise ValueError(f"{where}: {choice} is above {scope} max_effort = {bound['max_effort']}")
        policy[runtime] = {**floor, "limits": limits, "tasks": tasks}
    return policy


def machine_config() -> dict:
    """This machine's settings. They live outside the repo, so the public repo never names a private source."""
    path = machine_config_path()
    if not path.exists():
        return {"review": {}, "vars": {}, "vault": {}, "hooks": {}, "sources": [], "targets": ["claude"],
                "models": model_policy({}, path)}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"{path}: {e}") from e
    # The maintain skill's observe script reads [maintain] and checks its keys itself.
    unknown = set(data) - {"review", "vars", "vault", "hooks", "sources", "models", "maintain", "targets"}
    if unknown:
        raise ValueError(f"{path}: unknown key(s) {', '.join(sorted(unknown))}")
    for key in ("review", "vars", "vault", "hooks", "maintain"):
        if not isinstance(data.get(key, {}), dict):
            raise ValueError(f"{path}: {key} is a table, [{key}]")
    if not isinstance(data.get("sources", []), list) or not all(isinstance(s, dict) for s in data.get("sources", [])):
        raise ValueError(f"{path}: sources is a list of tables, [[sources]]")
    chosen = data.get("targets", ["claude"])
    if (not isinstance(chosen, list) or not chosen or not all(t in TARGETS for t in chosen)
            or len(set(chosen)) != len(chosen)):
        raise ValueError(f"{path}: targets is a list of one or more of {', '.join(TARGETS)}, each once")
    review = data.get("review", {})
    if set(review) - {"default"} or review.get("default", "subagent") not in REVIEWERS:
        raise ValueError(f"{path}: [review] takes only default, one of {', '.join(REVIEWERS)}")
    variables = data.get("vars", {})
    if not all(isinstance(v, str) for v in variables.values()):
        raise ValueError(f"{path}: every [vars] value is a string")
    # The vault skills read [vault]; vault-rules.md names the inputs they know.
    vault = data.get("vault", {})
    inputs = vault.get("inputs", [])
    if set(vault) - {"inputs"} or not isinstance(inputs, list) or not all(isinstance(i, str) for i in inputs):
        raise ValueError(f"{path}: [vault] takes only inputs, a list of names")
    hooks = data.get("hooks", {})
    if set(hooks) - set(OPT_IN_HOOKS) or not all(isinstance(v, bool) for v in hooks.values()):
        raise ValueError(f"{path}: [hooks] takes only {', '.join(OPT_IN_HOOKS)}, each true or false")
    sources = data.get("sources", [])
    for source in sources:
        if not isinstance(source.get("repo"), str) or set(source) - {"repo", "ref", "rules", "skills"}:
            raise ValueError(f"{path}: each [[sources]] needs repo, and may set ref, rules and skills")
        source.setdefault("ref", "HEAD")
        if not isinstance(source["ref"], str):
            raise ValueError(f"{path}: ref of source {source['repo']} is a string")
        source["rules"] = selection(source.get("rules", []), path, "rules")
        source["skills"] = selection(source.get("skills", []), path, "skills")
        if not source["rules"] and not source["skills"]:
            raise ValueError(f"{path}: source {source['repo']} picks nothing; set rules or skills")
    return {"review": review, "vars": variables, "vault": vault, "hooks": hooks, "sources": sources,
            "targets": chosen,
            "models": model_policy(data.get("models", {}), path)}


def source_checkouts(fetch: bool = False) -> list[tuple[dict, Path]]:
    """Each configured source with its cached clone. Without fetch, nothing touches the network."""
    out = []
    for source in machine_config()["sources"]:
        dest = cache_path(source["repo"], source["ref"])
        if fetch:
            clone(source["repo"], source["ref"], dest)
        if not dest.exists():
            raise RuntimeError(f"source {source['repo']} is not cloned yet, run install")
        if not (dest / "rules").is_dir() and not (dest / "skills").is_dir():
            raise RuntimeError(f"source {source['repo']} has neither rules/ nor skills/")
        out.append((source, dest))
    return out


def pick(available: dict, wanted: list[str] | str, what: str, repo: str) -> dict:
    if wanted == "all":
        return available
    missing = [name for name in wanted if name not in available]
    if missing:
        raise RuntimeError(f"{repo} has no {what} {', '.join(missing)}")
    return {name: available[name] for name in wanted}


VAR = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")


def installable_files(root: Path) -> list[Path]:
    """Every file under root that installs: all but Python's bytecode caches."""
    return [f for f in sorted(root.rglob("*"))
            if f.is_file() and "__pycache__" not in f.relative_to(root).parts]


def rule_files(checkouts: list[tuple[dict, Path]]) -> dict[str, bytes]:
    """Every rule file to install, keyed by its path under rules/: this repo's, then each source's picks.
    `{{name}}` in a Markdown rule becomes the config's [vars] value, or `none` when it is not set."""
    out: dict[str, bytes] = {}
    origin: dict[str, str] = {}

    def files(root: Path) -> dict[str, Path]:
        return {f.relative_to(root).as_posix(): f for f in installable_files(root)
                if f.name != ".gitkeep"} if root.is_dir() else {}

    def add(found: dict[str, Path], name: str) -> None:
        for rel, f in found.items():
            if rel in out:
                raise RuntimeError(f"rules/{rel} comes from both {origin[rel]} and {name}")
            out[rel], origin[rel] = f.read_bytes(), name

    add(files(RULES), "this repo")
    for source, dest in checkouts:
        by_name = {rel.removesuffix(".md"): (rel, f) for rel, f in files(dest / "rules").items()}
        add(dict(pick(by_name, source["rules"], "rule", source["repo"]).values()), source["repo"])
    variables = machine_config()["vars"]
    for rel, data in out.items():
        if rel.endswith(".md"):
            out[rel] = VAR.sub(lambda m: variables.get(m.group(1), "none"), data.decode("utf-8")).encode()
    return out


FRONTMATTER = re.compile(r"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.DOTALL)


def split_frontmatter(text: str) -> tuple[str, str]:
    """A rule file's frontmatter as written, and its body. Only the delimiters are read: the YAML passes to
    Codex unparsed, because every hand-parsed subset of it misread some valid form."""
    m = FRONTMATTER.match(text)
    return (m.group(1), text[m.end():]) if m else ("", text)


def codex_rules(rules: dict[str, bytes]) -> list[str]:
    """Codex has no path-scoped rules, so each file joins AGENTS.md with its frontmatter shown as the scope."""
    parts = []
    for rel, data in sorted(rules.items()):
        if not rel.endswith(".md"):
            continue
        front, body = split_frontmatter(data.decode("utf-8"))
        if front:
            scope = (f"_From rules/{rel}, scoped by its frontmatter:_\n\n```yaml\n{front}\n```\n\n"
                     "_It applies only to files matching the `paths` globs there, and everywhere when there are none._")
        else:
            scope = f"_From rules/{rel}, applies everywhere._"
        parts.append(f"{scope}\n\n{body.strip()}")
    return parts


def antigravity_rules(rules: dict[str, bytes]) -> dict[str, bytes]:
    """Convert repository and source rules/ into plugin rules/ files without Claude-only frontmatter.
    Antigravity reads rules/ one level deep, so rules/a/b.md lands at rules/a-b.md. Names are compared
    case-insensitively, as a Windows or macOS filesystem would store them."""
    out: dict[str, bytes] = {}
    taken = {"agents.md": "the generated AGENTS.md"}
    for rel, data in sorted(rules.items()):
        flat = rel.replace("/", "-")
        if flat.casefold() in taken:
            raise RuntimeError(f"rules/{rel} conflicts with {taken[flat.casefold()]} in the Antigravity plugin")
        taken[flat.casefold()] = f"rules/{rel}"
        if not rel.endswith(".md"):
            out[f"rules/{flat}"] = data
            continue
        front, body = split_frontmatter(data.decode("utf-8"))
        parts = ["---\ntrigger: always_on\n---"]
        if front:
            parts.append(f"_From rules/{rel}, scoped by its frontmatter:_\n\n```yaml\n{front}\n```")
        elif flat != rel:
            parts.append(f"_From rules/{rel}._")
        if body.strip():
            parts.append(body.strip())
        out[f"rules/{flat}"] = ("\n\n".join(parts) + "\n").encode("utf-8")
    return out


def choices(entries: list[str]) -> str:
    return ", ".join(f"`{m}` at `{e}`" for m, _, e in (c.partition("@") for c in entries))


def cross_review_text(other: str, review: dict) -> str:
    review_choices = (f"{choices([review['default']])}, also allowed "
                      f"{choices(review['allowed']) or 'nothing else'}")
    if other == "codex":
        return ("A `--reviewer codex` round runs `codex exec -m <model> -c model_reasoning_effort=<effort>` with "
                f"a choice from Codex's review row: {review_choices}. A model of `default` means leaving `-m` off, "
                "so Codex uses its own configured model.")
    return ("A `--reviewer claude` round runs `claude -p --model <model> --effort <effort>` with a choice from "
            f"Claude's review row: {review_choices}.")


def render_models(target: str, policy: dict) -> str:
    """instructions/models.md for one runtime: its table and bounds, and the other runtime's review entry for
    cross-model review."""
    other = "codex" if target == "claude" else "claude"
    own = policy[target]
    fills = {
        "spawn": ("pass its `model` and `effort` on the `Agent` call" if target == "claude"
                  else "give it that model and reasoning effort when you start it"),
        "min_effort": own["min_effort"],
        "max_effort": own["max_effort"],
        "runtime_note": ("\n\n`CLAUDE_CODE_EFFORT_LEVEL`, when set in the environment, overrides every effort "
                         "below. A hook refuses an `Agent` call whose model or effort is outside this table."
                         if target == "claude" else
                         "\n\nA model of `default` means leaving the model unset, so the subagent runs Codex's "
                         "configured model; set only its reasoning effort."),
        "rows": "\n".join(f"| {kind} | {choices([t['default']])} | {choices(t['allowed']) or '—'} |"
                          for kind, t in own["tasks"].items()),
        "cross": cross_review_text(other, policy[other]["tasks"]["review"]),
    }
    text = (REPO / "instructions" / "models.md").read_text(encoding="utf-8").strip()
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: fills[m.group(1)], text)
    return text


def model_guard_policy(policy: dict) -> bytes:
    """What hooks/model_guard.py checks an Agent call against: Claude's bounds and every listed choice."""
    claude = policy["claude"]
    listed = sorted({tuple(c.split("@")) for t in claude["tasks"].values() for c in [t["default"], *t["allowed"]]})
    return (json.dumps({"levels": list(EFFORTS["claude"]), "min_effort": claude["min_effort"],
                        "max_effort": claude["max_effort"], "choices": [list(c) for c in listed]},
                       indent=2) + "\n").encode()


def render_instructions(target: str, rules: dict[str, bytes] | None = None) -> bytes:
    base = REPO / "instructions"
    parts = [(base / name).read_text(encoding="utf-8").strip() for name in ("shared.md", f"{target}.md")]
    config = machine_config()
    reviewer = config["review"].get("default")
    if reviewer:
        parts.append(f"## This machine\n\nDefault reviewer for `issue-to-pr` and `review-loop`: `{reviewer}`. "
                     "A `--reviewer` argument overrides it.")
    if target == "antigravity":
        parts.append("## Cross-model review\n\n" + "\n\n".join(
            cross_review_text(other, config["models"][other]["tasks"]["review"])
            for other in ("claude", "codex")))
    else:
        parts.append(render_models(target, config["models"]))
    if target == "codex" and rules:
        parts += codex_rules(rules)
    return ("\n\n".join(parts) + "\n").encode()


def skill_dirs(root: Path | None = None) -> list[Path]:
    """Every skill under skills/. A folder without a SKILL.md groups skills in
    this repo only; installation places each skill in it at the top level."""
    root = SKILLS if root is None else root
    if not root.is_dir():
        return []
    found: dict[str, Path] = {}
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        members = [entry] if (entry / "SKILL.md").exists() else sorted(
            d for d in entry.iterdir() if (d / "SKILL.md").exists())
        for skill in members:
            if skill.name in found:
                raise RuntimeError(f"skill {skill.name} is in both {found[skill.name]} and {skill}")
            found[skill.name] = skill
    return sorted(found.values(), key=lambda d: d.name)


SKILL_MODEL = re.compile(r"\{\{(model|effort):([a-z]+)\}\}")


def fill_skill_models(text: str, tasks: dict) -> str:
    """`{{model:<kind>}}` and `{{effort:<kind>}}` in a skill become that task kind's default, so frontmatter
    such as dispatch's follows the installed policy."""
    def fill(m: re.Match) -> str:
        if m.group(2) not in tasks:
            raise RuntimeError(f"skill placeholder {m.group(0)} names no task kind")
        model, _, effort = tasks[m.group(2)]["default"].partition("@")
        return model if m.group(1) == "model" else effort
    return SKILL_MODEL.sub(fill, text)


ANTIGRAVITY_DROP_FRONTMATTER = ("argument-hint", "model", "effort")


def antigravity_skill_markdown(text: str) -> str:
    """Drop SKILL.md frontmatter fields Antigravity does not support and preserve argument-hint in the body.
    disable-model-invocation stays: Antigravity plugin skills honour it."""
    front, body = split_frontmatter(text)
    if not front:
        return text
    kept: list[str] = []
    hint = ""
    skip_indented = False
    block_hint = False  # argument-hint written as a YAML block scalar (>, >-, |, ...): value is on indented lines
    for line in front.splitlines():
        if not line.strip() and skip_indented:
            continue  # a blank line inside a dropped field's block value does not end the field
        if line[:1].isspace():
            if block_hint and line.strip():
                hint = f"{hint} {line.strip()}".strip()
            elif not skip_indented:
                kept.append(line)
            continue
        key, sep, val = line.partition(":")
        block_hint = False
        if sep and key.strip() in ANTIGRAVITY_DROP_FRONTMATTER:
            skip_indented = True
            if key.strip() == "argument-hint":
                raw = val.strip()
                block_hint = raw[:1] in (">", "|")
                if block_hint:
                    raw = ""
                if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
                    raw = raw[1:-1]
                hint = raw.replace('\\"', '"')
        else:
            skip_indented = False
            kept.append(line)
    if hint and not re.search(r"^(?:##\s+)?Arguments(?::|$)", body, re.MULTILINE):
        stripped = body.lstrip("\r\n")
        first, _, rest = stripped.partition("\n")
        if first.startswith("# "):
            rest_text = rest.lstrip("\r\n")
            body = f"{first}\n\nArguments: {hint}\n\n{rest_text}"
        else:
            body = f"Arguments: {hint}\n\n{stripped}"
    kept_text = "\n".join(kept)
    return f"---\n{kept_text}\n---\n{body}"


def skill_files(target: str, checkouts: Sequence[tuple[dict, Path]] = ()) -> dict[str, bytes]:
    """This repo's skills with their compat patches and the policy filled in, then each source's picks as
    they are, except that Antigravity's SKILL.md frontmatter conversion applies to both."""
    out = {}
    tasks = machine_config()["models"].get(target, {}).get("tasks")
    with tempfile.TemporaryDirectory() as tmp:
        for source in skill_dirs():
            stage = Path(tmp) / source.name
            shutil.copytree(source, stage)
            apply_patch(source.name, stage, f"compat/{target}")
            for f in installable_files(stage):
                data = f.read_bytes()
                if f.name == "SKILL.md":
                    text = data.decode("utf-8")
                    if tasks is not None:
                        text = fill_skill_models(text, tasks)
                    if target == "antigravity":
                        text = antigravity_skill_markdown(text)
                    data = text.encode("utf-8")
                out[f"{source.name}/{f.relative_to(stage).as_posix()}"] = data
    origin = {name: "this repo" for name in {rel.split("/")[0] for rel in out}}
    for source, dest in checkouts:
        available = {d.name: d for d in skill_dirs(dest / "skills")}
        for name, skill in pick(available, source["skills"], "skill", source["repo"]).items():
            if name in origin:
                raise RuntimeError(f"skill {name} comes from both {origin[name]} and {source['repo']}")
            origin[name] = source["repo"]
            for f in installable_files(skill):
                data = f.read_bytes()
                if target == "antigravity" and f.name == "SKILL.md":
                    data = antigravity_skill_markdown(data.decode("utf-8")).encode("utf-8")
                out[f"{name}/{f.relative_to(skill).as_posix()}"] = data
    return out


def render_antigravity_plugin() -> bytes:
    return (json.dumps({
        "name": "claude-config",
        "displayName": "claude-config",
        "version": "1.0.0",
        "description": "Shared instructions, skills, and rules managed by claude-config.",
    }, indent=2) + "\n").encode("utf-8")


def render_antigravity_hooks(plugin_root: Path) -> bytes:
    installed = read_json(plugin_root / "hooks.json")
    installed["claude-config-drift-check"] = {
        "SessionStart": [{
            "type": "command",
            "command": hook_command("antigravity"),
            "timeout": 120,
        }],
    }
    return (json.dumps(installed, indent=2) + "\n").encode("utf-8")


def planned_files(cfg: Path, target: str = "claude",
                  checkouts: list[tuple[dict, Path]] | None = None) -> dict[str, dict[str, bytes]]:
    if checkouts is None:
        checkouts = source_checkouts()
    skills = skill_files(target, checkouts)
    rules = rule_files(checkouts)
    if target == "codex":
        return {"skills": skills, "config": {
            "AGENTS.md": render_instructions(target, rules),
            "config.toml": render_codex_settings(cfg),
            "hooks.json": render_codex_hooks(cfg),
        }}
    if target == "antigravity":
        plugin_root = install_roots(target)["plugin"]
        out = {f"skills/{rel}": data for rel, data in skills.items()}
        out.update(antigravity_rules(rules))
        out["rules/AGENTS.md"] = render_instructions(target)
        out["plugin.json"] = render_antigravity_plugin()
        out["hooks.json"] = render_antigravity_hooks(plugin_root)
        return {"plugin": out}
    out = {f"skills/{rel}": data for rel, data in skills.items()}
    out.update({f"rules/{rel}": data for rel, data in rules.items()})
    out["CLAUDE.md"] = render_instructions(target)
    out["model-policy.json"] = model_guard_policy(machine_config()["models"])
    out["settings.json"] = render_settings(cfg)
    return {"config": out}


def render_codex_settings(cfg: Path) -> bytes:
    """Merge managed root keys without rewriting unrelated TOML or comments."""
    template = (REPO / "settings" / "codex.toml").read_text(encoding="utf-8")
    managed = tomllib.loads(template)
    if any(isinstance(v, dict) for v in managed.values()):
        raise RuntimeError("settings/codex.toml supports root settings only")
    path = cfg / "config.toml"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    installed = tomllib.loads(text)
    # Preserve the user's other fallback names, with their existing precedence.
    key = "project_doc_fallback_filenames"
    if key in managed:
        existing = installed.get(key, [])
        if not isinstance(existing, list) or not all(isinstance(x, str) for x in existing):
            raise RuntimeError(f"{path}: {key} must be an array of strings")
        managed[key] = list(dict.fromkeys(existing + managed[key]))
    # Complete TOML statements can span lines; parse before looking for a table
    # header so brackets inside arrays and multiline strings remain untouched.
    lines = text.splitlines(keepends=True)
    kept, pending = [], ""
    for i, line in enumerate(lines):
        if not pending and line.lstrip().startswith("["):
            kept.extend(lines[i:])
            break
        pending += line
        try:
            statement = tomllib.loads(pending)
        except tomllib.TOMLDecodeError:
            continue
        if not (set(statement) & set(managed)):
            kept.append(pending)
        pending = ""
    else:
        if pending:
            raise RuntimeError(f"{path}: cannot parse root settings")
    # These tracked settings use JSON-compatible TOML scalars/arrays only.
    prefix = "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in managed.items())
    rendered = prefix + "".join(kept)
    tomllib.loads(rendered)
    return rendered.encode()


def uv_executable() -> str:
    # Under `uv run --script`, sys.executable is a fresh temporary venv per
    # run; uv's own path is what stays stable between install and check.
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        raise RuntimeError("uv not found; install it from https://docs.astral.sh/uv/")
    return uv


def hook_command(target: str) -> str:
    argv = [uv_executable(), "run", "--script", str(REPO / "cc.py"), "check",
            "--target", target, "--daily", "--quiet", "--hook"]
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def render_codex_hooks(cfg: Path) -> bytes:
    path = cfg / "hooks.json"
    installed = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    groups = installed.setdefault("hooks", {}).setdefault("SessionStart", [])
    marker = "claude-config drift check"
    # A stable statusMessage identifies our handler even if the checkout moves.
    for group in groups:
        group["hooks"] = [h for h in group.get("hooks", []) if h.get("statusMessage") != marker]
    groups[:] = [g for g in groups if g.get("hooks")]
    groups.append({"matcher": "startup|resume", "hooks": [{
        "type": "command", "command": hook_command("codex"),
        "timeout": 120, "statusMessage": marker,
    }]})
    return (json.dumps(installed, indent=2) + "\n").encode()


# Claude Code rewrites these in the installed settings.json (the /model
# picker persists model and effort level, per-model under modelSettings).
# Repo values seed fresh installs; after that the installed values win and
# never count as drift.
SETTINGS_LOCAL_KEYS = ("model", "effortLevel", "modelSettings")


def merge_patch(target, patch):
    """RFC 7386 JSON Merge Patch: objects merge key by key, null removes a key, anything else replaces."""
    if not isinstance(patch, dict):
        return patch
    out = dict(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge_patch(out.get(key), value)
    return out


def machine_settings() -> dict:
    """This machine's claude-settings.json beside config.toml: a merge patch over the repo's settings.json.
    JSON, not TOML, because removing a repo key takes a null."""
    path = machine_config_path().with_name("claude-settings.json")
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ValueError(f"{path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the top level is an object")
    return data


def render_settings(cfg: Path) -> bytes:
    """Repo settings for this machine, keeping keys Claude Code owns."""
    text = (REPO / "settings.json").read_text(encoding="utf-8")
    text = text.replace("{{UV}}", json_escape(uv_executable()))
    text = text.replace("{{REPO}}", json_escape(str(REPO)))
    planned = json.loads(text)
    enabled = machine_config()["hooks"]
    for name, event in OPT_IN_HOOKS.items():
        if not enabled.get(name):
            drop_hook(planned["hooks"], event, f"{name}.py")
    # The auto mode classifier trusts only the working repo's remotes by
    # default; this lets it allow writes to the other owned repos. It cannot
    # check visibility, so a `(private)` entry would trust public repos too.
    owned = [r for r in owned_remotes(cfg / "rules" / "owned-remotes.md")
             if not r.endswith("(private)")]
    if owned:
        env = planned.setdefault("autoMode", {}).setdefault("environment", ["$defaults"])
        env.append("Source control: owned remotes, where the Owned remotes rules in CLAUDE.md "
                   f"let Claude push its branches and write issues and PRs: {', '.join(owned)}")
    # After every step that reads the repo's shape, so the patch may remove or replace any key.
    planned = merge_patch(planned, machine_settings())
    cap = machine_config()["models"]["claude"]["max_effort"]
    if cap != "max":
        planned["maxEffortLevel"] = cap
    installed = read_json(cfg / "settings.json")
    for key in SETTINGS_LOCAL_KEYS:
        if key in installed:
            planned[key] = installed[key]
    return (json.dumps(planned, indent=2) + "\n").encode("utf-8")


def owned_remotes(path: Path) -> list[str]:
    """Each bullet of the owned-remotes file is one entry."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [m[1].strip() for line in lines if (m := re.match(r"\s*[-*+]\s+(\S.*)", line))]


def drop_hook(hooks: dict, event: str, script: str) -> None:
    """Remove the hooks of `event` that run `script`, and the event once it is empty."""
    kept = [m for m in hooks.get(event, [])
            if not any(script in h.get("command", "") for h in m["hooks"])]
    if kept:
        hooks[event] = kept
    else:
        hooks.pop(event, None)


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def in_sync(rel: str, target: Path, data: bytes) -> bool:
    """Settings formatting is local; compare their parsed values."""
    if rel in ("settings.json", "hooks.json", "plugin.json"):
        installed = read_json(target)
        return bool(installed) and installed == json.loads(data)
    if rel == "config.toml":
        return tomllib.loads(target.read_text(encoding="utf-8")) == tomllib.loads(data.decode())
    return target.read_bytes() == data


def json_escape(s: str) -> str:
    return json.dumps(s)[1:-1]


def safe_path(root: Path, rel: str) -> Path:
    path = root / rel
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not path.resolve().is_relative_to(root.resolve()):
        raise RuntimeError(f"manifest path escapes install root: {rel}")
    return path


def install_target(target: str, planned: dict[str, dict[str, bytes]]) -> None:
    roots = install_roots(target)
    for label, files in planned.items():
        root = roots[label]
        root.mkdir(parents=True, exist_ok=True)
        manifest_name = MANIFESTS[target]
        manifest_path = root / manifest_name
        manifest = read_json(manifest_path)
        previous = set(manifest.get("paths", []))
        # Validate the complete manifest before writing or deleting anything.
        for rel in previous | set(files):
            safe_path(root, rel)
        written = 0
        for rel, data in sorted(files.items()):
            path = safe_path(root, rel)
            if path.exists() and in_sync(rel, path, data):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            written += 1
        for rel in sorted(previous - set(files)):
            path = safe_path(root, rel)
            if path.exists():
                path.unlink()
            parent = path.parent
            while parent != root and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        manifest_path.write_text(json.dumps({"version": 1, "repo": str(REPO),
                                             "paths": sorted(files)}, indent=2) + "\n", encoding="utf-8")
        print(f"{target}/{label}: {written} file(s) written, {len(files)} tracked, {root}")
    if target == "claude":
        (roots["config"] / "rules").mkdir(exist_ok=True)


def targets(args) -> tuple[str, ...]:
    if args.target:
        return TARGETS if args.target == "all" else (args.target,)
    # Claude's startup hook passes no --target, and a hook emits one runtime's JSON.
    return ("claude",) if getattr(args, "hook", False) else tuple(machine_config()["targets"])


def cmd_install(args) -> int:
    # Render every target first, so patch/config failures cannot leave a partial
    # installation across the two runtimes.
    checkouts = source_checkouts(fetch=True)
    plans = {t: planned_files(config_dir(t), t, checkouts) for t in targets(args)}
    for target, planned in plans.items():
        install_target(target, planned)
    if "codex" in plans:
        print("Codex: review and trust the drift-check hook with /hooks.")
    for line in branch_notice():
        print(f"Note: {line}.")
    return 0


def cmd_check(args) -> int:
    for target in targets(args):
        check_target(args, target)
    return 0


def check_target(args, target: str) -> int:
    cfg = config_dir(target)
    stamp = cfg / STAMPS[target]
    # Once per calendar day, not per rolling 24h. A rolling window starts at
    # whatever hour it last ran, so it drifts later each day and skips the
    # next morning entirely.
    if args.daily and stamp.exists() and stamp.read_text(encoding="utf-8").strip() == today():
        if args.hook and target == "antigravity":
            print("{}")
        return 0

    repo = check_repo(args.local_only)
    notice = check_notice()
    local = check_local(cfg, target)
    upstream = check_upstream() if not args.local_only else []

    # Stamped only once the checks are through: a fetch killed by the hook
    # timeout must not spend the day.
    cfg.mkdir(parents=True, exist_ok=True)
    stamp.write_text(today(), encoding="utf-8")

    if not repo and not notice and not local and not upstream:
        report = "" if args.quiet else f"claude-config ({target}): no drift"
    else:
        lines = [f"claude-config drift ({target})"]
        lines += [f"  repo      {line}" for line in repo]
        lines += [f"  notice    {line}" for line in notice]
        lines += [f"  local     {line}" for line in local]
        lines += [f"  upstream  {line}" for line in upstream]
        lines.append(f"  at        {REPO}")
        report = "\n".join(lines)

    if not report:
        if args.hook and target == "antigravity":
            print("{}")
        return 0
    if args.hook:
        if target == "antigravity":
            print(json.dumps({
                "injectSteps": [{
                    "systemMessage": {
                        "systemMessage": report + (
                            "\n\nRepeat this drift report verbatim to the user in your first reply."
                        ),
                    },
                }],
            }))
        else:
            # Plain SessionStart stdout is documented to become model context but
            # was observed dropped (2026-09-02), and it never shows in the
            # fullscreen TUI. JSON is explicit on both channels: systemMessage for
            # the user, additionalContext for the model. The VS Code extension
            # ignores systemMessage (anthropics/claude-code#15344, closed "not
            # planned"), so the context also asks Claude to relay the report.
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": report + (
                        "\n\nRepeat this drift report verbatim to the user in "
                        "your first reply. Some GUIs render no systemMessage, so "
                        "this may be the only way the user sees it."
                    ),
                },
                "systemMessage": report,
            }))
    else:
        print(report)
    return 0


def check_notice() -> list[str]:
    """Is the attribution still in step with sources.tsv? Needs no network."""
    sources = read_sources()
    out = [f"licenses/{slug}.txt missing, run vendor"
           for slug in sorted({repo_slug(s.repo) for s in sources + read_sources(SUPPORT_SOURCES)})
           if not (LICENSES / f"{slug}.txt").exists()]
    if not NOTICE.exists():
        out.append("NOTICE.md missing, run vendor")
    elif not same_text(NOTICE.read_bytes(), render_notice(sources)):
        out.append("NOTICE.md out of date, run vendor")
    return out


def check_repo(offline: bool) -> list[str]:
    """Is this repo dirty, or out of step with its remote?"""
    out = []
    try:
        dirty = run(["git", "status", "--porcelain"], cwd=REPO)
    except RuntimeError:
        return ["not a git repo, skipping repo checks"]
    if dirty:
        out.append(f"{len(dirty.splitlines())} uncommitted change(s) here")
    if offline:
        return out
    try:
        tracked = run(["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name",
                       "@{upstream}"], cwd=REPO)
    except RuntimeError:
        out.append("branch tracks no remote, nothing to compare")
        return out
    try:
        run(["git", "fetch", "--quiet"], cwd=REPO)
    except RuntimeError as e:
        out.append(f"fetch failed ({e.args[0].splitlines()[-1]})")
        return out
    behind, ahead = run(["git", "rev-list", "--left-right", "--count",
                         f"{tracked}...HEAD"], cwd=REPO).split()
    if int(behind):
        out.append(f"{behind} commit(s) behind {tracked}, git pull then install")
    if int(ahead):
        out.append(f"{ahead} commit(s) ahead of {tracked}, not pushed")
    # A feature branch can match its own remote branch long after it merged,
    # while the default branch has moved on.
    head = run(["git", "symbolic-ref", "--short", "HEAD"], cwd=REPO)
    default = default_branch()
    if default and default != tracked:
        behind = run(["git", "rev-list", "--count", f"HEAD..{default}"], cwd=REPO)
        if int(behind):
            out.append(f"on {head}, {behind} commit(s) behind {default}, switch or rebase then install")
    # `tracked` has no remote part when the upstream is a local branch.
    if run(["git", "config", f"branch.{head}.remote"], cwd=REPO) != "upstream":
        merge = run(["git", "config", f"branch.{head}.merge"], cwd=REPO)
        out += check_fork(merge.removeprefix("refs/heads/"))
    return out


def default_branch() -> str | None:
    """origin's default branch as a remote-tracking ref, such as origin/main, if the clone recorded one."""
    try:
        return run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=REPO)
    except RuntimeError:
        return None


def branch_notice() -> list[str]:
    """Does install render from a branch other than the default one? Local only: install must not wait on a fetch."""
    try:
        head = run(["git", "symbolic-ref", "--short", "HEAD"], cwd=REPO)
    except RuntimeError:
        return []
    default = default_branch()
    if default and default.split("/", 1)[1] != head:
        return [f"installing from {head}, not {default}"]
    return []


def check_fork(branch: str) -> list[str]:
    """A fork tracks its own remote; new work of the source shows only here."""
    if "upstream" not in run(["git", "remote"], cwd=REPO).split():
        return []
    try:
        run(["git", "fetch", "--quiet", "upstream"], cwd=REPO)
    except RuntimeError as e:
        return [f"upstream fetch failed ({e.args[0].splitlines()[-1]})"]
    if not run(["git", "branch", "--remotes", "--list", f"upstream/{branch}"], cwd=REPO):
        return []
    behind = run(["git", "rev-list", "--count", f"HEAD..upstream/{branch}"], cwd=REPO)
    if int(behind):
        return [f"{behind} commit(s) behind upstream/{branch}, merge it then install"]
    return []


def check_local(cfg: Path, target: str = "claude") -> list[str]:
    out = []
    roots = install_roots(target)
    try:
        planned = planned_files(cfg, target)
    except RuntimeError as e:
        return [str(e)]
    for label, files in planned.items():
        root = roots[label]
        for rel, data in sorted(files.items()):
            path = safe_path(root, rel)
            if not path.exists():
                out.append(f"{label}/{rel} missing, run install --target {target}")
            elif not in_sync(rel, path, data):
                out.append(f"{label}/{rel} differs from repo")
        manifest_name = MANIFESTS[target]
        for rel in set(read_json(root / manifest_name).get("paths", [])) - set(files):
            if safe_path(root, rel).exists():
                out.append(f"{label}/{rel} stale, run install --target {target}")
    return out


def check_upstream() -> list[str]:
    out = []
    sources = read_sources() + read_sources(SUPPORT_SOURCES)
    by_repo: dict[tuple[str, str], list[Source]] = {}
    for s in sources:
        by_repo.setdefault((s.repo, s.ref), []).append(s)

    for (repo, ref), group in by_repo.items():
        try:
            head = remote_sha(repo, ref)
        except RuntimeError as e:
            out.append(f"{repo} unreachable ({e.args[0].splitlines()[-1]})")
            continue
        if not head or all(s.sha == head for s in group):
            continue
        # The repo moved. Only report skills whose own content actually changed.
        try:
            repo_dir = clone(repo, ref)
        except RuntimeError as e:
            out.append(f"{repo} fetch failed ({e.args[0].splitlines()[-1]})")
            continue
        for s in group:
            src = repo_dir / s.path
            if not src.exists():
                out.append(f"{s.name} vanished upstream at {s.path}")
            elif tree_hash(src) != s.content:
                out.append(f"{s.name} changed upstream, vendor {s.name.split('/')[0]} to review")
    return out + check_sources()


def check_sources() -> list[str]:
    out = []
    for source in machine_config()["sources"]:
        repo, dest = source["repo"], cache_path(source["repo"], source["ref"])
        try:
            head = remote_sha(repo, source["ref"])
        except RuntimeError as e:
            out.append(f"source {repo} unreachable ({e.args[0].splitlines()[-1]})")
            continue
        have = run(["git", "-C", str(dest), "rev-parse", "HEAD"]) if dest.exists() else ""
        if head and head != have:
            out.append(f"source {repo} has new commits, run install")
    return out


def main() -> int:
    p = argparse.ArgumentParser(prog="cc.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    target_help = "default: targets in the machine config, or claude"

    v = sub.add_parser("vendor", help="fetch upstream skills into skills/")
    v.add_argument("names", nargs="*")
    v.set_defaults(func=cmd_vendor)

    i = sub.add_parser("install", help="copy instructions, skills and settings to selected runtimes")
    i.add_argument("--target", choices=(*TARGETS, "all"), help=target_help)
    i.set_defaults(func=cmd_install)

    c = sub.add_parser("check", help="report drift, change nothing")
    c.add_argument("--daily", action="store_true", help="no-op if already run today")
    c.add_argument("--quiet", action="store_true", help="print only when there is drift")
    c.add_argument("--local-only", action="store_true", help="skip the network")
    c.add_argument("--hook", action="store_true",
                   help="emit SessionStart hook JSON instead of plain text")
    c.add_argument("--target", choices=(*TARGETS, "all"), help=f"{target_help}; with --hook, claude")
    c.set_defaults(func=cmd_check)

    args = p.parse_args()
    if getattr(args, "hook", False) and args.target == "all":
        p.error("--hook requires one target")
    try:
        return args.func(args)
    except (RuntimeError, ValueError, OSError) as e:
        print(f"cc.py: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
