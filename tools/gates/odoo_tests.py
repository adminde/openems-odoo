"""Odoo tests of the repository, run once before every pull request. Exit 0 green, 1 red,
2 environment error or not checked.

Installs the dependencies into a fresh database of the local Odoo 20.0 test environment,
then the addons to test with --test-enable. Without options it runs on the final state of
the branch only: a clean working tree that contains the newest base branch, the
upstream of the local branch 20.0. The diff against it decides what it tests:

  nothing          only files outside the addons, for example documentation
  some addons      the changed addons
  every addon      the requirements, checklog-odoo.cfg or tools/gates/ changed, which
                   holds the pins of the OCA sources

--addons tests the named addons on any state while developing.

The full output of Odoo goes to tools/gates/odoo-tests.log. Red are a failed install, a
failed test outside baselines/odoo-tests.txt, every ERROR or CRITICAL line and every
WARNING that belongs to this repository: logged by one of its addons, raised from its
files or logged by Odoo while it installs the addons to test. Warnings of the
dependencies are listed and stay green. checklog-odoo.cfg ignores lines altogether.
"""

import argparse
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from types import SimpleNamespace

import odoo_test_env
from common import (
    CACHE,
    ENV,
    GATE_CACHE,
    GATES,
    GREEN,
    NOT_CHECKED,
    RED,
    ROOT,
    SERIES,
    VERDICTS,
    Unavailable,
    base,
    commit_state,
    fetch_base,
    git,
    manifestoo,
    own_addons,
    refuse_store_python,
    run,
    source_checkouts,
    write_report,
)

BASELINE = GATES / "baselines" / "odoo-tests.txt"
LOG = GATES / "odoo-tests.log"
# Changes that reach every addon: what gets installed, how the log is judged and how the
# run itself works.
EVERYTHING = (
    "requirements.txt",
    "test-requirements.txt",
    "checklog-odoo.cfg",
    "tools/gates/",
)
DEPENDENCIES, TESTS = "install dependencies", "install and test"
RECORD = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \d+ (\w+) \S+ ([\w.]+): (.*)$")
SHOWN = 30


class Record(SimpleNamespace):
    """One line of the Odoo log with the lines that follow it, such as a traceback."""

    def text(self, lines=None):
        body = self.lines if lines is None else self.lines[:lines]
        more = len(self.lines) - len(body)
        tail = f"\n    ... {more} more lines in the log" if more > 0 else ""
        return "\n".join(body) + tail


def final_state():
    """None on the final state of the branch, else the reason why it is not."""
    try:
        upstream = fetch_base()
    except Unavailable as exc:
        return f"the base branch cannot be fetched: {exc}"
    if commit_state()[1]:
        return "the working tree has uncommitted or untracked changes, commit them first"
    if run(["git", "merge-base", "--is-ancestor", upstream, "HEAD"]).returncode != 0:
        return f"the branch does not contain the newest {upstream}, merge it first"
    return None


def scope(args, mine):
    """The addons to test and why."""
    if args.addons:
        names = [a for a in args.addons.split(",") if a]
        unknown = [a for a in names if a not in mine]
        if unknown:
            raise Unavailable(f"no addon of this repository: {', '.join(unknown)}")
        return sorted(names), "named with --addons"
    upstream = base()[2]
    changed = git("diff", "--name-only", f"{upstream}...HEAD").split()
    reach = sorted({f for f in changed if f.startswith(EVERYTHING)})
    if reach:
        more = " and more" if len(reach) > 5 else ""
        return mine, f"changed {', '.join(reach[:5])}{more}"
    touched = sorted({f.split("/")[0] for f in changed} & set(mine))
    if not touched:
        return [], f"no addon changed against {upstream}"
    return touched, f"changed {', '.join(touched)}"


def test_env():
    """The Python of the test environment and its addons path of the Odoo core. The
    variables point to another environment, else the one of odoo_test_env.py."""
    base = odoo_test_env.base_dir()
    python = odoo_test_env.user_env(odoo_test_env.PYTHON_VAR)
    if not python and odoo_test_env.venv_python(base).exists():
        python = str(odoo_test_env.venv_python(base))
    addons = odoo_test_env.user_env(odoo_test_env.ADDONS_PATH_VAR) or str(base / "odoo" / "addons")
    return python, addons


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


@contextmanager
def one_run_at_a_time():
    """Lets one run at a time use the venv, which all worktrees and the Odoo tests of the
    other Odoo repositories share. The lock holds the process id, so the lock of a killed
    run does not block."""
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
                owner_text = owner or "unknown"
                print(f"Waiting for the Odoo tests of process {owner_text}.", flush=True)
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


def prepare(python, core):
    """Installs the requirements into the venv and fetches the pinned sources. Returns
    the addons path."""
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
                raise Unavailable(proc.stdout + proc.stderr)
    try:
        sources = source_checkouts()
    except Unavailable as exc:
        raise Unavailable(f"Pinned sources not available: {exc}") from exc
    return [ROOT, *sources, *(p for p in core.split(",") if p)]


def run_odoo(python, addons_path, tested):
    """Runs both steps into the log. Returns the exit code of each step that ran."""
    proc = manifestoo(
        addons_path,
        "list-depends",
        "--separator=,",
        select=("--select-include", ",".join(tested)),
    )
    if proc.returncode != 0:
        raise Unavailable(proc.stdout + proc.stderr)
    depends = [d for d in proc.stdout.strip().split(",") if d and d not in tested]
    # The process id in the name tells the filestore of a killed run from the one of a
    # run in another worktree, which still needs it.
    database = f"openems_odoo_gate_{os.getpid()}"
    # A data folder of its own, so the filestore of the test database goes with it.
    data_dir = CACHE / "data"
    for old in (data_dir / "filestore").glob("openems_odoo_gate_*"):
        pid = old.name.rpartition("_")[2]
        if not pid.isdigit() or not odoo_test_env.process_alive(int(pid)):
            remove_tree(old)
    # The dependencies are installed first, so only the tests of the addons to test run.
    # Like oca_init_test_database of the OCA CI, without demo data, which Odoo leaves out
    # by default, and without auto install, so that the second step installs and tests
    # every addon to test that would otherwise come in as an auto install.
    steps = (
        (DEPENDENCIES, ["-i", ",".join(depends or ["base"]), "--skip-auto-install"]),
        (TESTS, ["-i", ",".join(tested), "--test-enable"]),
    )
    codes = {}
    try:
        # The server and the test database go with the container when it ends.
        with (
            odoo_test_env.postgres() as (host, port, user),
            LOG.open("w", encoding="utf-8") as log,
        ):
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
                # The HTTP tests need a server of their own. A free port keeps the runs
                # of several worktrees and a local Odoo on 8069 apart.
                "--http-interface",
                odoo_test_env.HOST,
                "--http-port",
                str(free_port()),
                "--stop-after-init",
            ]
            for name, extra in steps:
                print(f"{name}: {extra[1].count(',') + 1} addons", flush=True)
                start = time.monotonic()
                log.write(f"==== {name}\n")
                log.flush()
                proc = subprocess.run([*odoo, *extra], stdout=log, stderr=subprocess.STDOUT)
                codes[name] = proc.returncode
                took = round(time.monotonic() - start)
                log.write(f"==== {name}: exit {proc.returncode} after {took} s\n")
                log.flush()
                print(f"{name}: exit {proc.returncode} after {took} s", flush=True)
                if proc.returncode != 0 and name == DEPENDENCIES:
                    break
    finally:
        remove_tree(data_dir / "filestore" / database)
    return codes


def records():
    """The records of the log with the step they belong to."""
    step, current = None, None
    for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("==== "):
            step = line[5:].split(":")[0]
            current = None
            continue
        match = RECORD.match(line)
        if match:
            level, logger, message = match.groups()
            current = Record(step=step, level=level, logger=logger, message=message, lines=[line])
            yield current
        elif current is not None:
            current.lines.append(line)


def addon_of(logger):
    parts = logger.split(".")
    return parts[2] if len(parts) > 2 and parts[:2] == ["odoo", "addons"] else None


def belongs_to_us(record, mine):
    addon = addon_of(record.logger)
    if addon:
        return addon in mine
    if record.logger == "py.warnings":
        return any(re.search(rf"[\\/]{re.escape(a)}[\\/]", record.message) for a in mine)
    # Odoo logs about the addons it loads, and in the second step those are ours.
    return record.step == TESTS


def judge(mine, tested, codes, known):
    ignore = [
        re.compile(line.strip())
        for line in (ROOT / "checklog-odoo.cfg").read_text(encoding="utf-8").splitlines()
        if line.startswith((" ", "\t")) and line.strip()
    ]
    failures, ours, foreign = [], [], []
    for record in records():
        if record.level not in ("WARNING", "ERROR", "CRITICAL"):
            continue
        if any(p.search(record.lines[0]) for p in ignore):
            continue
        if record.level == "ERROR" and re.match(r"(FAIL|ERROR): ", record.message) and addon_of(record.logger):
            test = record.message.split(": ", 1)[1]
            record.test = f"{addon_of(record.logger)} {test}"
            failures.append(record)
        elif record.logger == "odoo.tests.result" or (
            record.logger == "odoo.modules.loading" and re.match(r"Module \w+: \d+ failures", record.message)
        ):
            # Totals of the failures that are judged one by one above.
            continue
        elif record.level != "WARNING" or belongs_to_us(record, mine):
            ours.append(record)
        else:
            foreign.append(record)
    new = [f for f in failures if f.test not in known]
    failed = {f.test for f in failures}
    # A known failure counts as fixed only when its addon was tested to the end.
    finished = codes.get(TESTS) is not None
    fixed = sorted(t for t in known if finished and t.split(" ")[0] in tested and t not in failed)
    exits = [f"{name}: exit {code}" for name, code in codes.items() if code != 0]
    # A failed test alone also sets the exit code, which a known failure must not turn red.
    unexplained = exits and not failures and not ours
    return SimpleNamespace(
        failures=failures,
        new=new,
        fixed=fixed,
        ours=ours,
        foreign=foreign,
        exits=exits,
        unexplained=unexplained,
    )


def report(result):
    if result.new:
        print(f"\nFailed tests: {len(result.new)}")
        for record in result.new:
            print(f"\n{record.text(25)}")
    known = [f for f in result.failures if f not in result.new]
    if known:
        print(f"\nKnown failures (baseline): {len(known)}")
        print("\n".join(f"  {f.test}" for f in known))
    if result.fixed:
        print("\nFixed failures, remove them from the baseline:")
        print("\n".join(f"  {t}" for t in result.fixed))
    if result.ours:
        print(f"\nErrors and warnings of this repository: {len(result.ours)}")
        for record in result.ours[:SHOWN]:
            print(f"\n[{record.step}] {record.text(10)}")
        if len(result.ours) > SHOWN:
            print(f"\n... {len(result.ours) - SHOWN} more in the log")
    if result.foreign:
        counts = Counter(f"{r.logger}: {r.message}" for r in result.foreign)
        print(f"\nWarnings of the dependencies, not red: {len(result.foreign)}")
        for line, count in counts.most_common(SHOWN):
            print(f"  {count}x {line}")
    if result.exits and (result.unexplained or result.ours or result.new):
        print("\n" + "\n".join(result.exits))


def odoo_tests(args):
    mine = own_addons()
    if not args.addons:
        reason = final_state()
        if reason:
            print(f"Not the final state: {reason}.")
            print("While developing, test single addons with --addons.")
            return RED, None
    tested, why = scope(args, mine)
    print(f"Addons to test: {', '.join(tested) or 'none'} ({why})", flush=True)
    if not tested:
        print("Nothing to test.")
        return GREEN, {"addons": [], "why": why}
    python, core = test_env()
    if not python:
        print(
            f"No Odoo {SERIES} test environment in {odoo_test_env.base_dir()}, "
            f"and {odoo_test_env.PYTHON_VAR} is not set."
        )
        print("Set it up with: python tools/gates/odoo_test_env.py")
        return NOT_CHECKED, None
    proc = run([python, "-c", "import odoo.release as r; print(r.series)"])
    if proc.returncode != 0 or proc.stdout.strip() != SERIES:
        print(f"{python} provides no Odoo {SERIES}: {proc.stdout}{proc.stderr}")
        return ENV, None
    known = set()
    if BASELINE.exists():
        known = {
            line.strip()
            for line in BASELINE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        }
    print(f"Log: {LOG}", flush=True)
    with one_run_at_a_time():
        addons_path = prepare(python, core)
        codes = run_odoo(python, addons_path, tested)
    result = judge(mine, tested, codes, known)
    report(result)
    red = result.new or result.fixed or result.ours or result.unexplained
    entry = {
        "addons": tested,
        "why": why,
        "failed_tests": len(result.new),
        "known_failures": len(result.failures) - len(result.new),
        "own_findings": len(result.ours),
        "foreign_warnings": len(result.foreign),
        "log": str(LOG),
    }
    return (RED if red else GREEN), entry


def main():
    refuse_store_python()
    parser = argparse.ArgumentParser(description="Odoo tests of openems-odoo, once before every pull request.")
    parser.add_argument("--addons", help="comma separated addons to test, on any state of the branch")
    args = parser.parse_args()
    commit, dirty = commit_state()
    start = time.monotonic()
    try:
        code, entry = odoo_tests(args)
    except (Unavailable, odoo_test_env.Fail) as exc:
        print(exc)
        code, entry = ENV, None
    seconds = round(time.monotonic() - start, 1)
    verdict = VERDICTS[code]
    state = " with uncommitted changes" if dirty else ""
    print(f"\nCommit {commit}{state}, {seconds} s")
    print(verdict.upper())
    write_report(
        "odoo-tests",
        {
            "commit": commit,
            "dirty": dirty,
            "result": verdict,
            "seconds": seconds,
            **(entry or {}),
        },
    )
    # Not checked is never green.
    return ENV if code == NOT_CHECKED else code


if __name__ == "__main__":
    sys.exit(main())
