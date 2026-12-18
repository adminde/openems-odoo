"""Helpers of the gate scripts check.py and odoo_tests.py."""

import json
import os
import subprocess
import sys
from pathlib import Path

import odoo_test_env

ROOT = Path(__file__).resolve().parents[2]
GATES = ROOT / "tools" / "gates"
SOURCES = GATES / "oca-addons.json"
REPORT = GATES / "last-run.json"

GREEN, RED, ENV, NOT_CHECKED = 0, 1, 2, 3
VERDICTS = {
    GREEN: "green",
    RED: "red",
    ENV: "environment error",
    NOT_CHECKED: "not checked",
}
SERIES = odoo_test_env.SERIES
# Beside the gate caches of the other Odoo 20.0 repositories, whose lock of the Odoo
# tests it shares.
GATE_CACHE = odoo_test_env.cache_root() / "gate"
CACHE = GATE_CACHE / "openems-odoo"
# manifestoo reads the manifests in the locale encoding, which is cp1252 on Windows.
os.environ["PYTHONUTF8"] = "1"


class Unavailable(Exception):
    pass


def refuse_store_python():
    """Stops when the Python of the Microsoft Store runs the script. Windows redirects its
    writes under %LOCALAPPDATA% into its package folder, where the Odoo of the test
    environment does not find the addons, and every process it starts inherits that, so
    it cannot hand over to another Python either."""
    if "\\WindowsApps\\" in sys.executable:
        script = Path(sys.argv[0]).as_posix()
        print(f"The Python of the Microsoft Store cannot run the gate. Run: py {script}")
        sys.exit(2)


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


def git(*args, cwd=None):
    proc = run(
        ["git", *args],
        cwd=cwd or ROOT,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    if proc.returncode != 0:
        raise Unavailable(f"git {' '.join(args[:2])}: {proc.stderr.strip()}")
    return proc.stdout


def base():
    """The branch that pull requests go to as remote, ref on the remote and tracking branch:
    the upstream of the local branch of the series, for example origin/20.0. The checkout
    names it, so the gates work with any name of the remote. ODOO_GATE_REMOTE names the
    remote instead, for a worktree whose local branch of the series tracks another fork."""
    remote = os.environ.get("ODOO_GATE_REMOTE")
    if remote:
        return remote, f"refs/heads/{SERIES}", f"{remote}/{SERIES}"
    fields = "%(upstream:remotename)%00%(upstream:remoteref)%00%(upstream:short)"
    out = git("for-each-ref", f"--format={fields}", f"refs/heads/{SERIES}").strip()
    remote, ref, tracking = ([*out.split("\0"), "", ""])[:3]
    if not tracking:
        raise Unavailable(
            f"the local branch {SERIES} has no upstream, set it with "
            f"git branch --set-upstream-to <remote>/{SERIES} {SERIES}, or name the remote in "
            "ODOO_GATE_REMOTE"
        )
    return remote, ref, tracking


def fetch_base():
    """Fetches the base branch into its tracking branch, whatever the refspec of the remote
    covers, and returns the tracking branch. A local upstream needs no fetch."""
    remote, ref, tracking = base()
    if remote and remote != ".":
        git("fetch", "-q", remote, f"+{ref}:refs/remotes/{tracking}")
    return tracking


def own_addons():
    return sorted(p.parent.name for p in ROOT.glob("*/__manifest__.py"))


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


def manifestoo(addons_path, *args, select=("-d", ".")):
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
            *select,
            *args,
        ]
    )


def commit_state():
    """The commit the run checks, and whether the working tree differs from it."""
    head = git("rev-parse", "--short", "HEAD").strip()
    dirty = bool(git("status", "--porcelain", "--untracked-files=normal").strip())
    return head, dirty


def read_report():
    try:
        report = json.loads(REPORT.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return {k: v for k, v in report.items() if k in ("check", "odoo-tests")}


def write_report(key, entry):
    """Keeps the last result of each gate script in last-run.json of this worktree."""
    report = read_report()
    report[key] = entry
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def summary(results):
    """Prints one line per step and returns the overall exit code."""
    width = max(len(r["step"]) for r in results)
    for r in results:
        print(f"  {r['step']:<{width}}  {r['result']:<17}  {r['seconds']:>7} s")
    verdicts = [r["result"] for r in results]
    if "red" in verdicts:
        overall = RED
    elif "environment error" in verdicts:
        overall = ENV
    else:
        overall = GREEN
    line = {GREEN: "GREEN", RED: "RED", ENV: "ENVIRONMENT ERROR"}[overall]
    open_steps = [r["step"] for r in results if r["result"] == "not checked"]
    if open_steps:
        line += f" (not checked: {', '.join(open_steps)})"
    print(line)
    return overall
