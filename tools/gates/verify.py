#!/usr/bin/env python3
"""Gate of the repository. Exit 0 green, 1 red, 2 environment error.

The Odoo series is the one of the branch, taken from the version of the addon manifests.

Stages:
  pre-commit       pre-commit on all files, no untracked file may be left over.
  unreleased-deps  requirements.txt and test-requirements.txt name no URL or path.
  manifests        manifestoo: license compatibility and development status (default
                   Beta) of the addons of this repository against their dependencies.
                   The dependencies come from the manifests of the Odoo core of the
                   series and of the pinned sources of tools/gates/oca-addons.json, both
                   fetched from GitHub into a cache. Findings in baselines/manifests.txt
                   are known and may only be removed.
  odoo-tests       Installs the addons of this repository with --test-enable into a
                   fresh database of the local Odoo test environment of the series and
                   fails on every warning or error in the log outside checklog-odoo.cfg.

A stage that cannot run without a missing part of the environment is "not checked".
It never counts as green: the last line names it, and with --strict the gate is red.

Writes the result of every stage to tools/gates/last-run.json.
"""

import argparse
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import odoo_test_env

ROOT = Path(__file__).resolve().parents[2]
GATES = ROOT / "tools" / "gates"
BASELINE = GATES / "baselines" / "manifests.txt"
SOURCES = GATES / "oca-addons.json"

GREEN, RED, ENV, NOT_CHECKED = 0, 1, 2, 3
VERDICTS = {
    GREEN: "green",
    RED: "red",
    ENV: "environment error",
    NOT_CHECKED: "not checked",
}
SERIES = odoo_test_env.SERIES
ODOO_URL = "https://github.com/odoo/odoo.git"
CORE_DIRS = ("addons", "odoo/addons")
# manifestoo takes a folder as addon only with both files.
ADDON_FILES = ("__manifest__.py", "__init__.py")
# Beside the gate cache of oros-odoo, whose lock it shares (see one_run_at_a_time).
GATE_CACHE = odoo_test_env.cache_root() / "gate"
CACHE = GATE_CACHE / "openems-odoo"
# manifestoo reads the manifests in the locale encoding, which is cp1252 on Windows.
os.environ["PYTHONUTF8"] = "1"


class Unavailable(Exception):
    pass


def free_port():
    with socket.socket() as probe:
        probe.bind((odoo_test_env.HOST, 0))
        return probe.getsockname()[1]


def remove_tree(path):
    """Removes a folder although Odoo writes the files of its filestore read only."""

    def writable(func, name, _exc):
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if path.exists():
        shutil.rmtree(path, onerror=writable)


def run(cmd, cwd=ROOT, **kwargs):
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def has_module(name):
    return run([sys.executable, "-c", f"import {name}"]).returncode == 0


def own_addons():
    return sorted(p.parent.name for p in ROOT.glob("*/__manifest__.py"))


def stage_pre_commit():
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


def stage_unreleased_deps():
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
        return RED
    return GREEN


def git(*args, cwd=None):
    proc = run(["git", *args], cwd=cwd or ROOT, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if proc.returncode != 0:
        raise Unavailable(f"git {' '.join(args[:2])}: {proc.stderr.strip()}")
    return proc.stdout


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


def source_checkouts():
    """Checkouts of the sources of tools/gates/oca-addons.json, each at its pin."""
    folders = []
    for spec in json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]:
        repo = CACHE / "sources" / spec["name"]
        if not (repo / ".git").exists():
            repo.mkdir(parents=True, exist_ok=True)
            git("init", "-q", cwd=repo)
        if run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip() != spec["sha"]:
            git("fetch", "-q", "--depth=1", spec["url"], spec["sha"], cwd=repo)
            git("checkout", "-q", "--force", "FETCH_HEAD", cwd=repo)
        folders.append(repo)
    return folders


def manifestoo(addons_path, *args):
    return run(
        [
            sys.executable,
            "-m",
            "manifestoo",
            "--no-addons-path-from-import-odoo",
            "--odoo-series",
            SERIES,
            "--addons-path",
            ",".join(str(p) for p in addons_path),
            "-d",
            ".",
            *args,
        ]
    )


def dependency_path():
    """Addons path of every dependency, or None and the reason why it is missing."""
    try:
        core, label = core_manifests()
        return core + source_checkouts(), label
    except Unavailable as exc:
        return None, str(exc)


def stage_manifests():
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
    if new or gone or (missing and addons_path):
        return RED
    return GREEN if addons_path else NOT_CHECKED


def stage_odoo_tests():
    # The variables point to another environment, else the one of odoo_test_env.py.
    base = odoo_test_env.base_dir()
    python = odoo_test_env.user_env(odoo_test_env.PYTHON_VAR)
    if not python and odoo_test_env.venv_python(base).exists():
        python = str(odoo_test_env.venv_python(base))
    if not python:
        print(f"No Odoo {SERIES} test environment in {base}, and {odoo_test_env.PYTHON_VAR} is not set.")
        print("Set it up with: python tools/gates/odoo_test_env.py")
        return NOT_CHECKED
    addons = odoo_test_env.user_env(odoo_test_env.ADDONS_PATH_VAR) or str(base / "odoo" / "addons")
    proc = run([python, "-c", "import odoo.release as r; print(r.series)"])
    if proc.returncode != 0 or proc.stdout.strip() != SERIES:
        print(f"{python} provides no Odoo {SERIES}: {proc.stdout}{proc.stderr}")
        return ENV
    with one_run_at_a_time():
        return odoo_tests(python, addons)


@contextmanager
def one_run_at_a_time():
    """Lets one gate run at a time use the venv, which all worktrees and, for 20.0, the
    gate of oros-odoo share. The lock holds the process id, so the lock of a killed run
    does not block."""
    GATE_CACHE.mkdir(parents=True, exist_ok=True)
    lock = GATE_CACHE / "odoo-tests.lock"
    waiting = False
    while True:
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                owner = lock.read_text().strip()
                age = time.time() - lock.stat().st_mtime
            except FileNotFoundError:
                continue
            # An empty lock is still being written by its owner, unless that died first.
            dead = not owner and age > 60
            if dead or owner.isdigit() and not odoo_test_env.process_alive(int(owner)):
                lock.unlink(missing_ok=True)
                continue
            if not waiting:
                print(f"Waiting for the odoo-tests of process {owner or 'unknown'}.")
                waiting = True
            time.sleep(5)
            continue
        with os.fdopen(handle, "w") as stream:
            stream.write(str(os.getpid()))
        break
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def odoo_tests(python, addons):
    for req in ("requirements.txt", "test-requirements.txt"):
        if (ROOT / req).exists():
            proc = run(
                [
                    python,
                    "-m",
                    "pip",
                    "install",
                    "-q",
                    "--disable-pip-version-check",
                    "-r",
                    req,
                ]
            )
            if proc.returncode != 0:
                print(proc.stdout + proc.stderr)
                return ENV
    try:
        sources = source_checkouts()
    except Unavailable as exc:
        print(f"Pinned sources not available: {exc}")
        return ENV
    core = [p for p in addons.split(",") if p]
    addons_path = [ROOT, *sources, *core]
    mine = own_addons()
    proc = manifestoo(addons_path, "list-depends", "--separator=,")
    if proc.returncode != 0:
        print(proc.stdout + proc.stderr)
        return ENV
    depends = [d for d in proc.stdout.strip().split(",") if d and d not in mine]
    # The process id in the name tells the filestore of a killed run from the one of a
    # run in another worktree, which still needs it.
    database = f"openems_odoo_gate_{os.getpid()}"
    # A data folder of its own, so the filestore of the test database goes with it.
    data_dir = CACHE / "data"
    for old in (data_dir / "filestore").glob("openems_odoo_gate_*"):
        pid = old.name.rpartition("_")[2]
        if not pid.isdigit() or not odoo_test_env.process_alive(int(pid)):
            remove_tree(old)
    ignore = [
        re.compile(line.strip())
        for line in (ROOT / "checklog-odoo.cfg").read_text(encoding="utf-8").splitlines()
        if line.startswith((" ", "\t")) and line.strip()
    ]
    level = re.compile(r"^\S+ \S+ \d+ (WARNING|ERROR|CRITICAL) ")
    # The dependencies are installed first, so only the tests of this repository run.
    # Like oca_init_test_database of the OCA CI, without demo data, which Odoo leaves
    # out by default, and without auto install, so that the second step installs and
    # tests every addon of this repository that would otherwise come in as an auto
    # install.
    steps = (
        (
            "install dependencies",
            ["-i", ",".join(depends or ["base"]), "--skip-auto-install"],
        ),
        ("install and test", ["-i", ",".join(mine), "--test-enable"]),
    )
    findings = []
    try:
        # The server and the test database go with the container when it ends.
        with odoo_test_env.postgres() as (host, port, user):
            odoo = [
                python,
                "-c",
                "import odoo.cli, sys; sys.exit(odoo.cli.main())",
                "-d",
                database,
                "--db_host",
                host,
                "--db_user",
                user,
                "--db_port",
                port,
                "--addons-path",
                ",".join(str(p) for p in addons_path),
                "--data-dir",
                str(data_dir),
                # The HTTP tests need a server of their own. A free port keeps the gate
                # runs of several worktrees and a local Odoo on 8069 apart.
                "--http-interface",
                odoo_test_env.HOST,
                "--http-port",
                str(free_port()),
                "--stop-after-init",
            ]
            for name, extra in steps:
                proc = run([*odoo, *extra])
                for line in (proc.stdout + proc.stderr).splitlines():
                    if level.match(line) and not any(p.search(line) for p in ignore):
                        findings.append(f"{name}: {line}")
                if proc.returncode != 0:
                    findings.append(f"{name}: exit {proc.returncode}")
                    break
    except odoo_test_env.Fail as exc:
        print(exc)
        return ENV
    finally:
        remove_tree(data_dir / "filestore" / database)
    print("\n".join(findings[:40]))
    return RED if findings else GREEN


STAGES = (
    ("pre-commit", stage_pre_commit),
    ("unreleased-deps", stage_unreleased_deps),
    ("manifests", stage_manifests),
    ("odoo-tests", stage_odoo_tests),
)


def main():
    parser = argparse.ArgumentParser(description="Gate of openems-odoo.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="a stage that is not checked makes the gate red",
    )
    strict = parser.parse_args().strict
    results = []
    for name, stage in STAGES:
        print(f"== {name}", flush=True)
        start = time.monotonic()
        code = stage()
        seconds = round(time.monotonic() - start, 1)
        verdict = VERDICTS.get(code, "red")
        print(f"== {name}: {verdict} ({seconds} s)", flush=True)
        results.append({"stage": name, "result": verdict, "seconds": seconds})
    verdicts = [r["result"] for r in results]
    open_stages = [r["stage"] for r in results if r["result"] == "not checked"]
    if "red" in verdicts or (strict and open_stages):
        overall = RED
    elif "environment error" in verdicts:
        overall = ENV
    else:
        overall = GREEN
    report = {"result": VERDICTS[overall], "strict": strict, "stages": results}
    (GATES / "last-run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    counts = ", ".join(f"{verdicts.count(v)} {v}" for v in VERDICTS.values() if v in verdicts)
    print(f"Stages: {counts} of {len(results)}")
    line = {GREEN: "GREEN", RED: "RED", ENV: "ENVIRONMENT ERROR"}[overall]
    if open_stages:
        noun = "stage" if len(open_stages) == 1 else "stages"
        line += f" ({len(open_stages)} {noun} not checked: {', '.join(open_stages)})"
    print(line)
    return overall


if __name__ == "__main__":
    sys.exit(main())
