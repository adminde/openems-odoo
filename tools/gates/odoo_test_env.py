#!/usr/bin/env python3
"""Sets up the local Odoo test environment of the gate stage odoo-tests.

The Odoo series is the one of the branch, taken from the version of the addon manifests,
so 18.0 gets an Odoo 18.0 and 20.0 an Odoo 20.0. Odoo runs from a venv on the
workstation, PostgreSQL in a Docker container that the gate starts for each run and
removes again. A second run only checks and completes it. Everything lies under
%LOCALAPPDATA%/oros-odoo/odoo-<series>-test (~/.cache elsewhere), which oros-odoo shares
for 20.0:

  odoo  shallow clone of github.com/odoo/odoo, branch of the series
  venv  Python 3.12 from uv with Odoo of the series, installed from the clone

The gate finds both there. It sets no variable in the user environment. The variables
ODOO<major>_TEST_PYTHON and ODOO<major>_TEST_ADDONS_PATH, such as ODOO20_TEST_PYTHON,
point the gate to another environment when they are set.
"""

import argparse
import ast
import hashlib
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = "3.12"
ODOO_URL = "https://github.com/odoo/odoo.git"
POSTGRES_IMAGE = "postgres:17"
HOST = "127.0.0.1"
USER = "odoo"
# Marks every container of the gate with the process id of its run, so that a run
# removes what a killed run left over.
LABEL = "openems-odoo.gate"
WINDOWS = os.name == "nt"


class Fail(Exception):
    pass


def addon_series():
    """The Odoo series of the branch, such as 20.0, from the versions of its manifests."""
    found = {
        ".".join(ast.literal_eval(path.read_text(encoding="utf-8"))["version"].split(".")[:2])
        for path in ROOT.glob("*/__manifest__.py")
    }
    if len(found) != 1:
        sys.exit(f"The manifests name not exactly one Odoo series: {sorted(found)}")
    return found.pop()


SERIES = addon_series()
PYTHON_VAR = f"ODOO{SERIES.split('.')[0]}_TEST_PYTHON"
ADDONS_PATH_VAR = f"ODOO{SERIES.split('.')[0]}_TEST_ADDONS_PATH"


def cache_root():
    root = os.environ.get("LOCALAPPDATA") if WINDOWS else None
    return Path(root or Path.home() / ".cache") / "oros-odoo"


def base_dir():
    return cache_root() / f"odoo-{SERIES}-test"


def venv_python(base):
    return base / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def user_env(name):
    """A variable of the environment, on Windows also from the user environment that
    processes started before it was set do not see."""
    if os.environ.get(name) or not WINDOWS:
        return os.environ.get(name)
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def docker(*args, check=True):
    docker_bin = shutil.which("docker")
    if not docker_bin:
        raise Fail("Docker is not installed.")
    proc = subprocess.run([docker_bin, *args], capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise Fail(f"docker {args[0]} failed: {proc.stderr.strip()}")
    return proc


def process_alive(pid):
    if WINDOWS:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def remove_leftovers():
    """Removes the containers of gate runs that were killed. The label holds the process
    id of the gate, so the containers of runs in other worktrees stay."""
    listing = docker(
        "ps",
        "-a",
        "--filter",
        f"label={LABEL}",
        "--format",
        f'{{{{.ID}}}} {{{{.Label "{LABEL}"}}}}',
    )
    stale = []
    for line in listing.stdout.splitlines():
        container, _, pid = line.partition(" ")
        if not pid.isdigit() or not process_alive(int(pid)):
            stale.append(container)
    if stale:
        docker("rm", "-f", *stale, check=False)


@contextmanager
def postgres():
    """A PostgreSQL server for one gate run, gone with all its data when the run ends.

    It listens on a free port of 127.0.0.1 only and trusts every login there, since it
    holds nothing but the test database of this run. The data lies in a tmpfs, so no
    volume is left behind.
    """
    remove_leftovers()
    name = f"openems-odoo-gate-{os.getpid()}"
    docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "--label",
        f"{LABEL}={os.getpid()}",
        "-p",
        f"{HOST}::5432",
        "-e",
        f"POSTGRES_USER={USER}",
        "-e",
        "POSTGRES_HOST_AUTH_METHOD=trust",
        "--tmpfs",
        "/var/lib/postgresql/data",
        POSTGRES_IMAGE,
        "-c",
        "fsync=off",
        "-c",
        "synchronous_commit=off",
        "-c",
        "full_page_writes=off",
    )
    try:
        port = docker("port", name, "5432/tcp").stdout.splitlines()[0].rsplit(":", 1)[1]
        # The entrypoint first runs a server on the socket only, so a TCP answer means
        # the final server is up.
        deadline = time.monotonic() + 60
        ready = ("exec", name, "pg_isready", "-q", "-h", HOST, "-U", USER)
        while docker(*ready, check=False).returncode != 0:
            if time.monotonic() > deadline:
                raise Fail(f"PostgreSQL in {name} did not come up within 60 seconds.")
            time.sleep(0.5)
        yield HOST, port, USER
    finally:
        docker("rm", "-f", name, check=False)


def check(proc, what):
    if proc.returncode != 0:
        raise Fail(f"{what} failed with exit {proc.returncode}.")


def setup_odoo(base):
    uv = shutil.which("uv")
    if not uv:
        raise Fail("uv is not installed: python -m pip install --user uv")
    check(
        subprocess.run([uv, "python", "install", PYTHON, "--quiet"]),
        f"uv python install {PYTHON}",
    )
    src = base / "odoo"
    if not (src / ".git").exists():
        check(
            subprocess.run(["git", "clone", "-q", "--depth=1", "-b", SERIES, ODOO_URL, str(src)]),
            "git clone odoo",
        )
    elif subprocess.run(["git", "-C", str(src), "fetch", "-q", "--depth=1", "origin", SERIES]).returncode == 0:
        subprocess.run(["git", "-C", str(src), "reset", "-q", "--hard", "FETCH_HEAD"])
    venv = base / "venv"
    python = venv_python(base)
    if not python.exists():
        check(
            subprocess.run([uv, "venv", "--quiet", "--python", PYTHON, "--seed", str(venv)]),
            "uv venv",
        )
    head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    requirements = src / "requirements.txt"
    stamp_file = venv / ".odoo-requirements"
    # Odoo needs packaging to parse versioned external dependencies of a manifest, mail
    # logs a warning without markdown2 and tours skip with a warning without
    # websocket-client, but its requirements list none of them.
    extra = ["packaging", "markdown2", "websocket-client"]
    stamp = " ".join([hashlib.sha256(requirements.read_bytes()).hexdigest(), head, *extra])
    if not stamp_file.exists() or stamp_file.read_text().strip() != stamp:
        pip = [uv, "pip", "install", "--quiet", "--python", str(python)]
        check(
            subprocess.run([*pip, "-r", str(requirements), *extra]),
            "Odoo requirements",
        )
        # A regular install, not an editable one: OCA packages (odoo-addon-*) create
        # site-packages/odoo/addons and would shadow an editable odoo as an empty
        # namespace package.
        check(
            subprocess.run([*pip, "--no-deps", "--reinstall-package", "odoo", str(src)]),
            "Odoo install",
        )
        stamp_file.write_text(stamp + "\n")
    check(
        subprocess.run(
            [
                python,
                "-c",
                f"import odoo.release as r, sys; print(r.version); sys.exit(r.series != '{SERIES}')",
            ]
        ),
        f"Import of Odoo {SERIES}",
    )
    return python, src / "addons"


def main():
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    base = base_dir()
    base.mkdir(parents=True, exist_ok=True)
    try:
        python, addons = setup_odoo(base)
        docker("pull", "-q", POSTGRES_IMAGE)
    except Fail as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Python: {python}")
    print(f"Addons: {addons}")
    print(f"Odoo {SERIES} test environment ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
