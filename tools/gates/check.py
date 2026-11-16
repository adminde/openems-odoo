"""Fast gate of the repository, run before every commit. Exit 0 green, 1 red, 2
environment error.

Steps, all by default or the ones named on the command line:
  pre-commit  pre-commit on all files, no untracked file may be left over.
  manifests   requirements.txt and test-requirements.txt name no URL or path, and
              manifestoo finds no license or development status conflict (default
              Beta) of the addons of this repository against their dependencies. The
              dependencies come from the manifests of the Odoo 20.0 core and of the
              pinned sources of tools/gates/oca-addons.json, both fetched from GitHub
              into a cache. Findings in baselines/manifests.txt are known and may only
              be removed.

Every step runs, also after a red one. A step that cannot run without a missing part of
the environment is "not checked", which never counts as green. The Odoo tests run apart
in odoo_tests.py, once before the pull request.
"""

import argparse
import os
import subprocess
import sys
import time

from common import (
    CACHE,
    ENV,
    GATES,
    GREEN,
    NOT_CHECKED,
    RED,
    ROOT,
    SERIES,
    VERDICTS,
    Unavailable,
    commit_state,
    git,
    manifestoo,
    read_report,
    refuse_store_python,
    run,
    source_checkouts,
    summary,
    write_report,
)

BASELINE = GATES / "baselines" / "manifests.txt"
ODOO_URL = "https://github.com/odoo/odoo.git"
CORE_DIRS = ("addons", "odoo/addons")
# manifestoo takes a folder as addon only with both files.
ADDON_FILES = ("__manifest__.py", "__init__.py")


def has_module(name):
    return run([sys.executable, "-c", f"import {name}"]).returncode == 0


def step_pre_commit():
    if not has_module("pre_commit"):
        print("pre-commit is not installed: python -m pip install --user pre-commit")
        return ENV
    pre_commit = [sys.executable, "-m", "pre_commit", "run", "--all-files"]
    env = dict(os.environ)
    if os.name == "nt":
        # On Windows the OCA generator writes requirements.txt with CRLF, and
        # mixed-line-ending turns it back to LF and fails on every run. That hook
        # runs on its own below, where only this rewrite of an unchanged file passes.
        env["SKIP"] = ",".join(filter(None, [env.get("SKIP"), "mixed-line-ending"]))
    proc = subprocess.run([*pre_commit, "--show-diff-on-failure", "--color=never"], cwd=ROOT, env=env)
    if proc.returncode != 0:
        return RED
    if os.name == "nt":
        proc = run([*pre_commit, "mixed-line-ending", "--color=never"])
        fixed = {line.split(":")[0] for line in proc.stdout.splitlines() if line.endswith(": fixed mixed line endings")}
        changed = run(["git", "diff", "--name-only", "requirements.txt"]).stdout.split()
        # A failure without a single fixed file is a crash of the hook, never a pass.
        if proc.returncode != 0 and (not fixed or fixed - {"requirements.txt"} or changed):
            print(proc.stdout + proc.stderr)
            print("\n".join(changed))
            return RED
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"]).stdout.split()
    if untracked:
        print("Untracked files, add them to git or to .gitignore:")
        print("\n".join(untracked))
        return RED
    return GREEN


def unreleased_deps():
    found = []
    for name in ("requirements.txt", "test-requirements.txt"):
        path = ROOT / name
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line and not line.startswith("#") and "/" in line:
                found.append(f"{name}:{number}: {line}")
    if found:
        print("Unreleased dependencies:")
        print("\n".join(found))
    return found


def core_manifests():
    """Folders with the manifests of the Odoo core, from a sparse clone."""
    repo = CACHE / f"odoo-{SERIES}"
    if not (repo / ".git").exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        git(
            "clone",
            "-q",
            "--depth=1",
            "--filter=blob:none",
            "--no-checkout",
            "-b",
            SERIES,
            ODOO_URL,
            str(repo),
        )
        git(
            "sparse-checkout",
            "set",
            "--no-cone",
            *(f"/{d}/*/{f}" for d in CORE_DIRS for f in ADDON_FILES),
            cwd=repo,
        )
    git("fetch", "-q", "--depth=1", "origin", SERIES, cwd=repo)
    git("checkout", "-q", "--force", "FETCH_HEAD", cwd=repo)
    commit = git("rev-parse", "--short", "HEAD", cwd=repo).strip()
    return [repo / d for d in CORE_DIRS], f"odoo {SERIES} {commit}"


def dependency_path():
    """Addons path of every dependency, or None and the reason why it is missing."""
    try:
        core, label = core_manifests()
        return core + source_checkouts(), label
    except Unavailable as exc:
        return None, str(exc)


def step_manifests():
    unreleased = unreleased_deps()
    if not has_module("manifestoo"):
        print("manifestoo is not installed: python -m pip install --user manifestoo")
        return ENV
    known = set()
    if BASELINE.exists():
        known = {
            line.strip()
            for line in BASELINE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        }
    addons_path, label = dependency_path()
    if addons_path is None:
        print(f"Dependencies not available: {label}")
        addons_path = []
    else:
        print(f"Dependencies from {label} and {len(addons_path) - 2} pinned sources")
    findings, missing = set(), set()
    checks = (
        ["check-licenses"],
        ["check-dev-status", "--default-dev-status=Beta"],
    )
    for check in checks:
        proc = manifestoo(addons_path, *check)
        for line in (proc.stdout + proc.stderr).splitlines():
            line = line.strip()
            if not line:
                continue
            if line.endswith(" not found"):
                missing.add(line.removesuffix(" not found"))
            else:
                findings.add(line)
        if proc.returncode not in (0, 1):
            print(proc.stdout + proc.stderr)
            return ENV
    new = sorted(findings - known)
    # Without the dependencies a known finding cannot show up, so none counts as fixed.
    gone = sorted(known - findings) if addons_path else []
    print(f"Known findings (baseline): {len(findings & known)}")
    for line in sorted(findings & known):
        print(f"  known: {line}")
    if gone:
        print("Fixed findings, remove them from the baseline:")
        print("\n".join(f"  {line}" for line in gone))
    if new:
        print("New findings:")
        print("\n".join(f"  {line}" for line in new))
    if missing:
        where = "in no pinned source" if addons_path else "not checked"
        print(f"Dependencies {where}: {len(missing)}")
        print("\n".join(f"  {name}" for name in sorted(missing)))
    if unreleased or new or gone or (missing and addons_path):
        return RED
    return GREEN if addons_path else NOT_CHECKED


STEPS = {
    "pre-commit": step_pre_commit,
    "manifests": step_manifests,
}


def main():
    refuse_store_python()
    parser = argparse.ArgumentParser(description="Fast gate of openems-odoo, the Odoo tests run in odoo_tests.py.")
    parser.add_argument("steps", nargs="*", metavar="step", help=", ".join(STEPS))
    names = parser.parse_args().steps or list(STEPS)
    unknown = [n for n in names if n not in STEPS]
    if unknown:
        parser.error(f"unknown step {', '.join(unknown)}, choose from {', '.join(STEPS)}")
    commit, dirty = commit_state()
    results = []
    for name in names:
        print(f"== {name}", flush=True)
        start = time.monotonic()
        code = STEPS[name]()
        seconds = round(time.monotonic() - start, 1)
        verdict = VERDICTS.get(code, "red")
        print(f"== {name}: {verdict} ({seconds} s)", flush=True)
        results.append({"step": name, "result": verdict, "seconds": seconds})
    print(f"Commit {commit}" + (" with uncommitted changes" if dirty else ""))
    # Steps run one by one on the same commit add up to one result. A working tree with
    # changes may differ between the runs, so its steps never add up.
    last = read_report().get("check", {})
    steps = {}
    if not dirty and not last.get("dirty") and last.get("commit") == commit:
        steps = {s["step"]: s for s in last.get("steps", [])}
    steps.update({r["step"]: r for r in results})
    results = [steps[name] for name in STEPS if name in steps]
    overall = summary(results)
    write_report(
        "check",
        {
            "commit": commit,
            "dirty": dirty,
            "result": VERDICTS[overall],
            "steps": results,
        },
    )
    return overall


if __name__ == "__main__":
    sys.exit(main())
