import io
import json
import logging
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from nf_core.components.components_differ import ComponentsDiffer

logging.getLogger("nf_core").setLevel(logging.ERROR)

DATA = Path(__file__).resolve().parent.parent / "data"
PIPELINES = DATA / "pipelines"
MODULES_REPO = DATA / "modules"
RESULTS = Path(__file__).resolve().parent.parent / "results"

# nf-core/modules master on 2026-11-22, same commit scripts/fetch_data.sh checks out
MODULES_REF = "46842d1ee933d20b78619d513aef7713ed121d72"
NFCORE_REPO = "https://github.com/nf-core/modules.git"


def git(*args):
    # autocrlf off: on Windows git would otherwise hand out CRLF files and every patch would fail
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(MODULES_REPO), *args],
                          capture_output=True, text=True)


def installed_modules(pipeline):
    """rows of (module, git_sha, patch) from a pipeline's modules.json"""
    mj = PIPELINES / pipeline / "modules.json"
    if not mj.exists():
        return []
    repo = json.loads(mj.read_text()).get("repos", {}).get(NFCORE_REPO, {})
    rows = []
    for org, mods in repo.get("modules", {}).items():
        for name, info in mods.items():
            rows.append({
                "pipeline": pipeline,
                "module": f"{org}/{name}",
                "git_sha": info.get("git_sha", ""),
                "patch": info.get("patch", ""),
            })
    return rows


def on_ref(sha):
    return git("merge-base", "--is-ancestor", sha, MODULES_REF).returncode == 0


def later_changes(sha, module):
    """commits after `sha` that touched the module, oldest first"""
    out = git("rev-list", "--reverse", f"{sha}..{MODULES_REF}", "--", f"modules/{module}").stdout
    return out.split()


def commit_date(sha):
    return git("log", "-1", "--format=%ad", "--date=short", sha).stdout.strip()


def changes_behind(sha, module):
    out = git("rev-list", "--count", f"{sha}..{MODULES_REF}", "--", f"modules/{module}").stdout.strip()
    return int(out) if out else None


def export_module(sha, module, dest):
    """write modules/<module> as it was at `sha` into dest, return its path (None if gone)"""
    res = subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(MODULES_REPO),
                          "archive", sha, f"modules/{module}"], capture_output=True)
    if res.returncode != 0:
        return None
    with tarfile.open(fileobj=io.BytesIO(res.stdout)) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # python < 3.10.12
            tar.extractall(dest)
    path = Path(dest) / "modules" / module
    return path if path.is_dir() else None


def try_patch(patch_file, module, sha, gnu_check=False):
    """
    Apply a pipeline's patch to the module as it was at `sha`.
    Uses nf-core tools' own patch code (what `nf-core modules update` runs).
    With gnu_check=True also returns the result of `patch --fuzz=0` for comparison.
    """
    tmp = tempfile.mkdtemp()
    try:
        mod_dir = export_module(sha, module, tmp)
        if mod_dir is None:
            return ("missing", "missing") if gnu_check else "missing"

        org, name = module.split("/", 1)
        try:
            ComponentsDiffer.try_apply_patch("modules", name, org, Path(patch_file), mod_dir)
            res = "applies"
        except LookupError:
            res = "fails"

        if not gnu_check:
            return res
        gnu = subprocess.run(
            ["patch", "-p0", "--dry-run", "--fuzz=0", "-s", "-f", "-i", str(Path(patch_file).resolve())],
            cwd=tmp, capture_output=True,
        )
        return res, ("applies" if gnu.returncode == 0 else "fails")
    finally:
        shutil.rmtree(tmp)


def changed_files(patch_file):
    lines = Path(patch_file).read_text(errors="ignore").splitlines()
    return sorted({l.split()[1].split("/")[-1] for l in lines if l.startswith("--- ")})


def changed_lines(patch_file):
    """set of +/- lines with whitespace squashed, used to compare two patches"""
    out = set()
    for line in Path(patch_file).read_text(errors="ignore").splitlines():
        if line[:1] in "+-" and not line.startswith(("+++", "---")):
            text = " ".join(line[1:].split())
            if text:
                out.add(line[0] + text)
    return out
