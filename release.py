"""Plan scrcpy updates and publish verified Windows builds via GitHub CLI."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import bundled_tools as tools

UPSTREAM = "Genymobile/scrcpy"
PIN_FILES = ["bundled_tools.py", "README.md", "README.zh-CN.md"]


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8").strip()


def api(path):
    return json.loads(run("gh", "api", "repos/" + path))


def version(value):
    if not re.fullmatch(r"[1-9][0-9]*\.[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError(f"Unexpected scrcpy version: {value!r}")
    parts = tuple(map(int, value.split(".")))
    return parts if len(parts) == 3 else (*parts, 0)


def app_version(tag):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected MirrorFlow tag vX.Y.Z")
    return tuple(map(int, tag[1:].split(".")))


def official(release):
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not tag.startswith("v"):
        raise ValueError("Expected an official stable release")
    number = tag[1:]
    version(number)
    name = f"scrcpy-win64-{tag}.zip"
    asset, = [a for a in release["assets"] if a["name"] == name and a["state"] == "uploaded"]
    digest = asset.get("digest") or ""
    if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"No valid SHA-256 for {name}")
    return number, digest[7:]


def update_plan(latest, upstream, current=tools.VERSION, checksum=tools.SHA256):
    new, digest = official(upstream)
    if version(new) <= version(current):
        if new == current and digest != checksum:
            raise ValueError("The existing official archive changed. Review manually.")
        return "skip", latest, current, checksum
    major, minor, patch = app_version(latest)
    mode = "draft" if version(new)[0] > version(current)[0] else "publish"
    return mode, f"v{major}.{minor}.{patch + 1}", new, digest


def pin(number, digest, root=Path(".")):
    version(number)
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid SHA-256")
    if number == tools.VERSION:
        if digest != tools.SHA256:
            raise ValueError("Cannot replace an existing pin")
        return
    for name in PIN_FILES:
        path = root / name
        text = path.read_bytes().decode("utf-8")
        if name == "bundled_tools.py":
            text = text.replace(f'VERSION = "{tools.VERSION}"', f'VERSION = "{number}"')
            text = text.replace(tools.SHA256, digest)
        else:
            for prefix in ("scrcpy ", "scrcpy-win64-v", "scrcpy/releases/tag/v"):
                text = text.replace(prefix + tools.VERSION, prefix + number)
        path.write_bytes(text.encode("utf-8"))


def title(tag, number):
    return f"MirrorFlow {tag} · scrcpy {number} · Windows x64"


def archive_name(tag, number):
    return f"MirrorFlow-{tag}-scrcpy-{number}-windows-x64.zip"


def plan():
    repo = os.environ["GITHUB_REPOSITORY"]
    event = os.environ["GITHUB_EVENT_NAME"]
    latest = api(repo + "/releases/latest")["tag_name"]
    app_version(latest)
    mode, tag, number, digest = "build", latest, tools.VERSION, tools.SHA256
    if event == "push":
        tag = os.environ["GITHUB_REF_NAME"]
        app_version(tag)
        mode = "tag"
    elif event == "schedule" or os.getenv("MODE") == "check":
        # After a major draft is published, reconcile main with its tested pin.
        source = run("git", "show", f"refs/tags/{latest}:bundled_tools.py")
        published = re.search(r'^VERSION = "([^"]+)"', source, re.M).group(1)
        if version(published) > version(number):
            number, digest = official(api(f"{UPSTREAM}/releases/tags/v{published}"))
            if number != published or f'SHA256 = "{digest}"' not in source:
                raise ValueError("Published source differs from official digest")
            mode = "sync"
        else:
            mode, tag, number, digest = update_plan(latest, api(UPSTREAM + "/releases/latest"))
            if mode in ("publish", "draft"):
                pending = api(repo + "/releases?per_page=100")
                # A read-only token may not see draft releases. A candidate
                # branch also reserves its version until review is complete.
                candidate = run("git", "branch", "-r", "--list", f"origin/automation/{tag}/scrcpy-*")
                if candidate or any(r["draft"] and r["name"] == title(tag, number) for r in pending):
                    print("::notice::Check the existing release candidate and draft before proceeding.")
                    mode = "skip"
                elif run("git", "tag", "--list", tag) or any(r["tag_name"] == tag for r in pending):
                    raise ValueError(f"{tag} is already reserved")
    print(f"Mode: {mode}, MirrorFlow {tag}, scrcpy {number}, SHA-256 {digest}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
        for key, value in dict(mode=mode, tag=tag, number=number, digest=digest, latest=latest).items():
            print(f"{key}={value}", file=out)


def publish(mode, tag, number, digest, latest):
    if mode not in ("tag", "publish", "draft", "sync"):
        raise ValueError("This mode does not allow publishing")
    app_version(tag)
    version(number)
    repo = os.environ["GITHUB_REPOSITORY"]
    if api(repo + "/releases/latest")["tag_name"] != latest:
        raise RuntimeError("Release changed during build. Run the check again.")
    if mode != "tag":
        if run("git", "ls-remote", "origin", "refs/heads/main").split()[0] != os.environ["GITHUB_SHA"]:
            raise RuntimeError("main changed during build. Run the check again.")
        pin(number, digest)
        run("git", "add", "--", *PIN_FILES)
        run("git", "-c", "user.name=github-actions[bot]", "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-m", f"Bundle official scrcpy {number} for Windows x64")
        if mode == "sync":
            run("git", "push", "origin", "HEAD:refs/heads/main")
            return
    path = Path("packages") / archive_name(tag, number)
    checksum = path.with_suffix(".zip.sha256")
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum.read_text("ascii").strip() != f"{sha}  {path.name}":
        raise ValueError("Package checksum mismatch")
    if any(r["tag_name"] == tag or r["name"] == title(tag, number)
           for r in api(repo + "/releases?per_page=100")):
        raise RuntimeError("Release already exists. Inspect Releases before retrying.")
    target = run("git", "rev-parse", "HEAD")
    if mode == "tag":
        if run("git", "rev-list", "-1", f"refs/tags/{tag}") != target:
            raise ValueError("Tag changed during build")
        options = ["--verify-tag"]
    else:
        if run("git", "ls-remote", "origin", f"refs/tags/{tag}"):
            raise RuntimeError("Tag already exists")
        # Keep candidate source reachable without changing main before approval.
        branch = f"refs/heads/automation/{tag}/scrcpy-{number}-{os.environ['GITHUB_RUN_ID']}"
        run("git", "push", "origin", f"HEAD:{branch}")
        options = ["--target", target]
    notes = (
        f"Windows x64 portable build with [scrcpy {number}](https://github.com/{UPSTREAM}/releases/tag/v{number}) "
        "and ADB. Extract the ZIP to a writable directory and run MirrorFlow.exe.\n\n"
        f"Windows x64 绿色版内置 scrcpy {number} 和 ADB。解压到可写目录后运行 MirrorFlow.exe。\n\n"
        f"scrcpy SHA-256 \x60{digest}\x60\n\nMirrorFlow ZIP SHA-256 \x60{sha}\x60"
    )
    print(run("gh", "release", "create", tag, str(path), str(checksum), "--draft",
              "--title", title(tag, number), "--notes", notes, *options))
    draft, = [r for r in api(repo + "/releases?per_page=100")
              if r["draft"] and r["name"] == title(tag, number)]
    if draft["tag_name"] != tag or (mode != "tag" and draft["target_commitish"] != target):
        raise ValueError("Unexpected draft tag or target. Inspect the draft.")
    expected = {path.name: "sha256:" + sha,
                checksum.name: "sha256:" + hashlib.sha256(checksum.read_bytes()).hexdigest()}
    if {a["name"]: a["digest"] for a in draft["assets"]} != expected:
        raise ValueError("Uploaded files failed verification. Inspect the draft.")
    if mode == "draft":
        print("Major upgrade awaiting manual review. Publish the draft as Latest after testing.")
        return
    make_latest = app_version(tag) > app_version(latest)
    run("gh", "api", "--method", "PATCH", f"repos/{repo}/releases/{draft['id']}",
        "-F", "draft=false", "-f", f"make_latest={str(make_latest).lower()}")
    if mode == "publish":
        run("git", "push", "origin", "HEAD:refs/heads/main")
        run("git", "push", f"--force-with-lease={branch}:{target}", "origin", f":{branch}")


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        plan()
    elif sys.argv[1] == "pin":
        pin(*sys.argv[2:])
    elif sys.argv[1] == "publish":
        publish(*sys.argv[2:])
