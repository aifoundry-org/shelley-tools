---
name: devvm
description: Use when setting up or operating a parallel-worktree development VM — cloning project repos into ~/dev/repos, giving each Shelley conversation its own git worktree (`<repo>: task`), adding a repo, refreshing main, or cleaning up worktrees with dev-worktree.
---

# devvm

## What it is

A layout for running many Shelley conversations on several repos in parallel
without them stepping on each other:

- `~/dev/repos/<repo>` — main clones, on the remote's default branch (usually `main`). Never edit here.
- `~/dev/worktrees/<repo>/<conversation-id>` — one git worktree per conversation, on branch `dev/<conversation-id>`.
- `dev-worktree` (in `/usr/local/bin`) — creates/lists worktrees, refreshes main clones, adds repos.
- Shelley hooks in `~/.config/shelley/hooks/` (symlinks into the shelley-tools checkout):
  - `new-conversation`: a top-level conversation whose first message starts with `<repo>:`
    (case-insensitive) or whose cwd is under `~/dev/repos/<repo>` / `~/dev/worktrees/<repo>`
    is moved into a fresh worktree named after its conversation id. Subagents and everything
    else are untouched. The prompt is not rewritten.
  - `status-bar`: shows `<repo> · <branch>`, click opens the git panel.
- `~/dev/AGENTS.md` — workflow rules for agents; `~/.config/shelley/AGENTS.md` gets a pointer line listing the repos.
- `~/dev/repos.txt` — the repo list (`URL` or `NAME=URL` per line); re-applied by every `install.sh` run.

## Setup (fresh VM)

```sh
git clone https://github.com/nekkoai/shelley-tools.git ~/dev/shelley-tools   # or anywhere
~/dev/shelley-tools/devvm/install.sh https://github.com/me/proj-a.git https://github.com/me/proj-b.git
# or: install.sh --file repos.txt     # copy a repos.txt from another VM
```

Full CLI reference (NAME=URL, --file, repos.txt precedence, exit codes) and an agent setup checklist:
`devvm/README.md` in the shelley-tools checkout (`readlink -f $(which dev-worktree)` locates it).

If another tool already owns a hook (e.g. shelley-tools/hooks links the whole hooks dir),
install.sh exits 3 and reports a CONFLICT without changing anything. Re-run with `--compose`:
the foreign hook is kept as `<hook>.chained` and runs first; devvm then adds its cwd routing
(new-conversation) or appends its item (status-bar).

## Command reference

```sh
dev-worktree list [repo]            # worktrees (and base branch) per repo
dev-worktree new <repo> <name>      # ~/dev/worktrees/<repo>/<name> on dev/<name>; idempotent; prints the path
dev-worktree refresh <repo>         # ff-only the main clone from origin (worktrees keep their base)
dev-worktree add <git-url> [name]   # clone one more repo (re-runs install.sh; records it in repos.txt)
```

## Recipes

- Start work: message `myrepo: implement X` → you are already in your worktree. Check with `git branch --show-current`.
- Started in the wrong place (e.g. a main clone)? `cd "$(dev-worktree new <repo> <name>)"` and work there.
- Newest main: `dev-worktree refresh <repo>` then, in the worktree, `git rebase main` (use the repo's base branch).
- Rename branch: `git branch -m dev/<id> fix/thing`.
- Clean up: `git -C ~/dev/repos/<repo> worktree remove ~/dev/worktrees/<repo>/<id> && git -C ~/dev/repos/<repo> branch -D dev/<id>`.
- Parallel servers/tests: unique port, socket, db and tmp dir per worktree; never restart shared services (incl. `shelley`).

## Trust & scope

- install.sh never modifies existing clones, worktrees, foreign hooks, or a foreign `~/dev/AGENTS.md`;
  it only reports conflicts (or chains hooks with `--compose`). Don't "fix" conflicts by deleting
  files without asking the user.
- A failing `new-conversation` hook aborts creation of every conversation. If you edit the hook,
  keep non-project chats a strict no-op and run the smoke test.
- Cloning private repos needs credentials (`gh auth login && gh auth setup-git`); `GIT_TERMINAL_PROMPT=0` is set so clones fail fast instead of hanging.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `<repo>: …` conversation stayed in the original cwd | Is `~/.config/shelley/hooks/new-conversation` our symlink? `ls -l ~/.config/shelley/hooks`; is the repo a clone in `~/dev/repos/`? |
| New conversations fail with a hook error | Run the hook by hand: `echo '{"prompt":"x: y","cwd":"/tmp","readonly":{"conversation_id":"t"}}' \| ~/.config/shelley/hooks/new-conversation`; a chained hook's failure is propagated. |
| `Refusing to use unexpected checkout` | `~/dev/worktrees/<repo>/<name>` exists but isn't that repo's worktree on `dev/<name>`; pick another name. |
| `refresh`: must be on main / has local changes | Someone edited the main clone; move those changes to a worktree branch first. |
| Hooks vanished after installing shelley-tools/hooks | That installer replaces the hooks dir; re-run `devvm/install.sh --compose`. |

## Verifying installation

```sh
dev-worktree list
ls -l ~/.config/shelley/hooks/
python3 <shelley-tools>/devvm/tests/smoke.py   # end-to-end, temp HOME + private Shelley
```
