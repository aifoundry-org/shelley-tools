#!/usr/bin/env python3
"""End-to-end test of devvm: install.sh + dev-worktree + hooks against a private Shelley.

Everything happens under a temporary HOME: fixture upstream repos, a fake
"other tool" that owns the hooks dir (like shelley-tools/hooks does), and a
`shelley -disable-llm-integration -predictable-only` server on a unix socket.
Never touches the real ~/.config/shelley, ~/dev or /usr/local/bin.

    python3 devvm/tests/smoke.py
"""
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
FIXTURE = ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test"]

OTHER_NEW_CONVERSATION = """#!/usr/bin/env bash
exec python3 "$(dirname "$0")/dispatch.py"
"""
OTHER_DISPATCH = """import json, sys
req = json.load(sys.stdin)
if req["prompt"].startswith("expand "):
    print(json.dumps({"prompt": "EXPANDED " + req["prompt"][7:]}))
"""


def tree(path):
    return sorted((str(p.relative_to(path)), p.is_symlink()) for p in path.rglob("*"))


with tempfile.TemporaryDirectory(prefix="devvm-smoke-") as tmp:
    home = Path(tmp)
    bindir = home / "bin"
    env = dict(os.environ, HOME=tmp, DEVVM_BIN_DIR=str(bindir),
               DEVVM_HEADLESS_SHELL=str(home / "fake-chrome/headless-shell"),
               PATH=f"{bindir}:{os.environ['PATH']}", GIT_CONFIG_NOSYSTEM="1")
    env.pop("GIT_DIR", None)

    def run(*args, check=True, **kwargs):
        proc = subprocess.run([str(a) for a in args], env=env, text=True, capture_output=True, **kwargs)
        if check and proc.returncode:
            raise RuntimeError(f"{args} -> {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        return proc

    def out(*args, **kwargs):
        return run(*args, **kwargs).stdout.strip()

    def git(path, *args):
        return out("git", "-C", path, *args)

    def install(*args):
        return run(TOOL / "install.sh", *args, check=False)

    def upstream(name, branch="main"):
        path = home / "upstream" / name
        out("git", "init", "-q", "-b", branch, path)
        git(path, *FIXTURE, "commit", "-q", "--allow-empty", "-m", f"{name} {branch}")
        return path

    for name in ("alpha", "beta", "tools-up", "gamma"):
        upstream(name)
    upstream("legacy", branch="trunk")
    up = home / "upstream"
    dev, repos = home / "dev", home / "dev/repos"

    chrome = home / "fake-chrome/headless-shell"
    chrome.parent.mkdir()
    chrome.write_text("#!/bin/sh\n")
    chrome.chmod(0o755)

    # Another tool already owns ~/.config/shelley/hooks as a dir symlink.
    other = home / "othertool/hooks"
    other.mkdir(parents=True)
    (other / "new-conversation").write_text(OTHER_NEW_CONVERSATION)
    (other / "dispatch.py").write_text(OTHER_DISPATCH)
    (other / "status-bar").write_text('#!/bin/sh\necho \'{"body": "other", "bgcolor": "navy"}\'\n')
    (other / "chat-message").write_text("#!/bin/sh\n")
    for f in other.iterdir():
        f.chmod(0o755)
    shelley_dir = home / ".config/shelley"
    shelley_dir.mkdir(parents=True)
    hooks = shelley_dir / "hooks"
    hooks.symlink_to(other)
    (shelley_dir / "AGENTS.md").write_text("You are running in an exe.dev VM.\n")
    before = tree(other)

    # 1. Repos from repos.txt + args; the foreign hooks dir is reported, not touched.
    dev.mkdir()
    (dev / "repos.txt").write_text(f"# my projects\n{up / 'alpha'}\n")
    r = install(up / "beta", up / "legacy")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "CONFLICT" in r.stdout and "--compose" in r.stdout, r.stdout
    assert hooks.is_symlink() and tree(other) == before
    for name in ("alpha", "beta", "legacy"):
        assert (repos / name / ".git").is_dir()
    assert git(repos / "legacy", "branch", "--show-current") == "trunk"

    # 2. --compose chains the other tool's hooks; NAME=URL picks the clone name.
    r = install("--compose", f"shelley-tools={up / 'tools-up'}")
    assert r.returncode == 0, r.stdout + r.stderr
    assert tree(other) == before, "never write into another tool's checkout"
    assert hooks.is_dir() and not hooks.is_symlink()
    assert (hooks / "chat-message").resolve() == other / "chat-message"
    assert (hooks / "new-conversation.chained").resolve() == other / "new-conversation"
    assert (hooks / "new-conversation").resolve() == TOOL / "hooks/new-conversation"
    assert (bindir / "dev-worktree").resolve() == TOOL / "bin/dev-worktree"
    if shutil.which("headless-shell", path=os.environ["PATH"]):
        assert "headless-shell: already on PATH" in r.stdout, r.stdout
    else:
        assert (bindir / "headless-shell").resolve() == chrome
    assert (dev / "AGENTS.md").resolve() == TOOL / "AGENTS.md"
    listed = (dev / "repos.txt").read_text().split()
    assert listed == ["#", "my", "projects", str(up / "alpha"), str(up / "beta"), str(up / "legacy"),
                      f"shelley-tools={up / 'tools-up'}"], listed
    pointer = (shelley_dir / "AGENTS.md").read_text()
    assert pointer.startswith("You are running") and "alpha, beta, legacy, shelley-tools" in pointer
    if shutil.which("shelley"):
        assert (shelley_dir / "devvm/SKILL.md").read_text() == (TOOL / "devvm.skill.md").read_text()

    # 3. Idempotent: re-running changes nothing and leaves work in progress alone.
    wip = Path(out("dev-worktree", "new", "alpha", "wip"))
    (wip / "uncommitted").write_text("keep me")
    snapshot = tree(home / ".config"), (shelley_dir / "AGENTS.md").read_text(), (dev / "repos.txt").read_text()
    for args in ((), ("--compose",)):
        r = install(*args)
        assert r.returncode == 0 and "CONFLICT" not in r.stdout and "cloned" not in r.stdout, r.stdout
    assert snapshot == (tree(home / ".config"), (shelley_dir / "AGENTS.md").read_text(),
                        (dev / "repos.txt").read_text())
    assert (wip / "uncommitted").read_text() == "keep me"
    assert not (hooks / "new-conversation.chained.chained").exists()
    r = install(f"alpha={up / 'beta'}")
    assert r.returncode == 3 and "alpha: ignoring" in r.stdout, r.stdout
    assert git(repos / "alpha", "remote", "get-url", "origin") == str(up / "alpha")
    (other / "end-of-turn").write_text("#!/bin/sh\n")
    assert install().returncode == 0
    assert (hooks / "end-of-turn").resolve() == other / "end-of-turn"

    # 4. Hooks called directly: chaining, subagents, junk input.
    def hook(name, request):
        return out(hooks / name, input=json.dumps(request))

    expanded = json.loads(hook("new-conversation", {
        "prompt": "expand this", "cwd": tmp, "readonly": {"conversation_id": "c1"}}))
    assert expanded == {"prompt": "EXPANDED this"}, expanded
    assert not hook("new-conversation", {"prompt": "alpha: sub", "cwd": str(wip), "readonly": {
        "is_subagent": True, "parent_id": "cX", "conversation_id": "sub"}})
    assert not hook("new-conversation", {"prompt": "alpha: no readonly"})
    assert not hook("new-conversation", {"prompt": "nope: x", "cwd": "relative/path",
                                         "readonly": {"conversation_id": "c2"}})
    status = json.loads(hook("status-bar", {"cwd": str(wip)}))
    assert status == {"body": [{"body": "other"}, {"body": "alpha · dev/wip", "action": "open_git"}],
                      "bgcolor": "navy"}, status
    assert json.loads(hook("status-bar", {"cwd": tmp})) == {"body": [{"body": "other"}], "bgcolor": "navy"}

    # 5. A later repo is one command.
    r = run("dev-worktree", "add", up / "gamma")
    assert (repos / "gamma/.git").is_dir() and "gamma" in (shelley_dir / "AGENTS.md").read_text()
    assert str(up / "gamma") in (dev / "repos.txt").read_text()

    # 6. A private Shelley routes concurrently created conversations.
    socket = home / "shelley.sock"
    with (home / "server.log").open("w+") as log:
        server = subprocess.Popen(["shelley", "-disable-llm-integration", "-predictable-only",
                                   "-db", home / "smoke.db", "serve", "-listen-unix", socket],
                                  cwd=home, env=env, stdout=log, stderr=log)
        try:
            def api(path, body=None):
                args = ["curl", "-sS", "--max-time", "25", "--unix-socket", socket, "-H", "X-Shelley-Request: 1"]
                if body is not None:
                    args += ["-H", "Content-Type: application/json", "--data", json.dumps(body)]
                raw = out(*args, f"http://localhost{path}")
                try:
                    return json.loads(raw)
                except ValueError as error:
                    raise RuntimeError(raw) from error

            run("curl", "-fsS", "--retry", "6", "--retry-all-errors", "--max-time", "8",
                "--unix-socket", socket, "http://localhost/version-check")

            def new(prompt, cwd=home):
                reply = api("/api/conversations/new", dict(message=prompt, cwd=str(cwd), model="predictable"))
                assert "conversation_id" in reply, reply
                return reply["conversation_id"]

            def check(repo, cid, base=None):
                path = dev / "worktrees" / repo / cid
                assert git(path, "branch", "--show-current") == f"dev/{cid}"
                assert git(path, "rev-parse", "HEAD") == git(repos / repo, "rev-parse", base or "HEAD")
                return path

            prompts = [("alpha", "Alpha: first task"), ("alpha", "alpha: second task"),
                       ("beta", ("third task", repos / "beta")), (None, "Unrelated conversation"),
                       ("shelley-tools", "Shelley-Tools: hyphenated repo"), (None, "note: not a repo"),
                       ("legacy", "legacy: non-main default branch"), ("gamma", "gamma: added later"),
                       (None, "expand through the chained hook")]
            with concurrent.futures.ThreadPoolExecutor() as pool:
                futures = [pool.submit(new, *(p if isinstance(p, tuple) else (p,))) for _, p in prompts]
                ids = [f.result() for f in futures]
            paths = {}
            for (repo, _), cid in zip(prompts, ids):
                if repo:
                    paths[cid] = check(repo, cid)
                else:
                    assert not any((dev / "worktrees").glob(f"*/{cid}")), cid
            assert git(paths[ids[6]], "rev-parse", "HEAD") == git(repos / "legacy", "rev-parse", "trunk")
            first, second = paths[ids[0]], paths[ids[1]]
            (first / "private-change").touch()
            assert not (second / "private-change").exists()
            assert out("dev-worktree", "new", "alpha", ids[0]) == str(first)

            check("alpha", new("A new task from a project directory", first))

            # 7. refresh fast-forwards the main clone; existing worktrees keep their base.
            old = git(first, "rev-parse", "HEAD")
            git(up / "alpha", *FIXTURE, "commit", "-q", "--allow-empty", "-m", "advance upstream")
            run("dev-worktree", "refresh", "alpha")
            assert git(repos / "alpha", "rev-parse", "main") != old
            assert git(first, "rev-parse", "HEAD") == old
            check("alpha", new("alpha: newest main"), base="main")
            print("PASS: install/compose/idempotence, concurrent routing, chained hooks, add, refresh")
        except BaseException:
            log.seek(0)
            print("\n".join(log.read().splitlines()[-20:]))
            raise
        finally:
            server.terminate()
            server.wait(timeout=8)
