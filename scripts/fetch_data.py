"""
Download the data snapshot: every pipeline at the commit in pipelines.lock, plus nf-core/modules.

Only modules.json and modules/ are extracted from each pipeline (that's all the notebooks read).
Uses git archive instead of a checkout, so it also works on Windows, where a few repos
have filenames git can't check out.

    python scripts/fetch_data.py
"""
import io
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MODULES_REF = "46842d1ee933d20b78619d513aef7713ed121d72"

# never let git rewrite line endings, patches won't apply otherwise
GIT = ["git", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", "-c", "core.protectNTFS=false"]

def run(*args, cwd=None):
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True)


def fetch_pipeline(name, sha):
    d = DATA / "pipelines" / name
    if (d / ".fetched").exists():
        return name, "ok"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / ".git").exists():
        run("init", "-q", cwd=d)
        run("remote", "add", "origin", f"https://github.com/nf-core/{name}.git", cwd=d)

    if run("fetch", "-q", "--depth", "1", "origin", sha, cwd=d).returncode != 0:
        return name, "fetch failed"

    # some pipelines have no modules.json or modules/
    paths = run("ls-tree", "--name-only", sha, "--", "modules.json", "modules", cwd=d).stdout.decode().split()
    if paths:
        arc = run("archive", sha, *paths, cwd=d)
        if arc.returncode != 0:
            return name, "archive failed: " + arc.stderr.decode().strip()
        with tarfile.open(fileobj=io.BytesIO(arc.stdout)) as tar:
            try:
                tar.extractall(d, filter="data")
            except TypeError:  # python < 3.10.12
                tar.extractall(d)

    (d / ".fetched").touch()
    return name, "ok"


def main():
    lock = (ROOT / "scripts" / "pipelines.lock").read_text().split("\n")[1:]
    pipelines = [line.strip().split(",") for line in lock if line.strip()]

    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda p: fetch_pipeline(*p), pipelines))

    failed = [(n, s) for n, s in results if s != "ok"]
    for n, s in failed:
        print(f"failed: {n} ({s})")
    with_modules = sum((DATA / "pipelines" / n / "modules.json").exists() for n, _ in pipelines)
    print(f"fetched {len(pipelines) - len(failed)} of {len(pipelines)} pipelines, {with_modules} have modules.json")

    mods = DATA / "modules"
    if not mods.exists():
        print("cloning nf-core/modules ...")
        subprocess.run([*GIT, "clone", "-q", "--filter=blob:none", "--no-checkout",
                        "https://github.com/nf-core/modules.git", str(mods)], check=True)
    if run("cat-file", "-e", MODULES_REF, cwd=mods).returncode != 0:
        run("fetch", "-q", "origin", cwd=mods)
    print("nf-core/modules ok" if run("cat-file", "-e", MODULES_REF, cwd=mods).returncode == 0
          else "nf-core/modules: pinned commit not found")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())