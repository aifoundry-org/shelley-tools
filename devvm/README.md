# devvm

Turn an exe.dev VM into a **parallel-worktree development VM** for one or more
projects: clone your repos once into `~/dev/repos/`, then every Shelley
conversation you start with `<repo>: <task>` automatically gets its own git
worktree (`~/dev/worktrees/<repo>/<conversation-id>`, branch
`dev/<conversation-id>`). Many conversations can work on the same repo at the
same time without clobbering each other, and the status bar shows
`<repo> · <branch>`.

---

## TL;DR

### On the VM

```sh
git clone https://github.com/nekkoai/shelley-tools.git ~/dev/shelley-tools
~/dev/shelley-tools/devvm/install.sh https://github.com/me/app.git https://github.com/me/lib.git
```

Then start a conversation with `app: add a /health endpoint`. Add another repo
later with one command:

```sh
dev-worktree add https://github.com/me/other.git
```

To reproduce a VM, copy its `~/dev/repos.txt` and run `install.sh --file repos.txt`.

### On your local machine

Nothing. (Private repos need credentials on the VM: `gh auth login && gh auth setup-git`.)

---

## Usage

```
install.sh [--compose] [--file FILE] [URL | NAME=URL]...
dev-worktree list [repo]
dev-worktree new <repo> <name>
dev-worktree refresh <repo>
dev-worktree add <git-url> [name]
```

- **install.sh** clones each repo on its default branch into `~/dev/repos/<name>`
  (name from the URL, or `NAME=URL`), records it in `~/dev/repos.txt`, links
  `dev-worktree` into `/usr/local/bin` (sudo-aware), links
  `/headless-shell/headless-shell` there too if the VM has it and it isn't on
  `PATH` yet (projects' chromedp tests look for it), links the hooks, installs
  `~/dev/AGENTS.md` and a pointer line in `~/.config/shelley/AGENTS.md`
  (listing the repos), and registers the `devvm` Shelley skill. Re-running it
  (with or without arguments) is safe and re-applies `repos.txt`.
  Exit status: `0` ok, `1` an error (e.g. clone failed), `3` unresolved conflicts.
- **dev-worktree new** is idempotent and serialized per repo with `flock`, so
  concurrent conversations can't race. Worktrees start from the local main
  clone's default branch (`origin/HEAD`, e.g. `main` or `trunk`).
- **dev-worktree refresh** fast-forwards the main clone from origin; existing
  worktrees keep their base (rebase them yourself).
- **Routing rules** (`new-conversation` hook): only top-level conversations
  (not subagents / not `parent_id`), whose first message starts with `<repo>:`
  (case-insensitive) or whose cwd is under `~/dev/repos/<repo>` or
  `~/dev/worktrees/<repo>`. The prompt is kept as typed. `note: …` with no
  such repo is left alone.

## Coexisting with other hook tools

Shelley has one hooks dir (`~/.config/shelley/hooks`) and one file per hook
name. install.sh **never overwrites** a hook it doesn't own and never writes
into another tool's checkout:

| Found | Default | `--compose` |
|---|---|---|
| no hook of that name | link ours | link ours |
| our link already | nothing | nothing |
| a foreign `new-conversation` / `status-bar` | report CONFLICT, exit 3 | rename it to `<hook>.chained`, link ours; ours runs it first |
| hooks dir is a symlink into another checkout (what [`../hooks`](../hooks) does) | report CONFLICT, exit 3 | replace the dir symlink with a real dir of per-entry symlinks (original target saved in `.devvm-was-link-to`; later re-runs mirror new entries), then as above |

Chaining semantics: the chained `new-conversation` gets the original stdin;
its `prompt`/`model`/`slug`/`cwd` output is kept and devvm then sets `cwd`
when the *original* prompt/cwd matches a repo. If the chained hook fails, the
conversation fails, as it would have without devvm. A chained `status-bar`'s
items (and row colors) come first; if it fails, a `⚠` item shows its error
and devvm's item still appears.

Installing `shelley-tools/hooks` **after** devvm moves devvm's hooks dir aside
(`*.bak.<ts>`); re-run `devvm/install.sh --compose` afterwards.

## Design notes

- A failing `new-conversation` hook aborts creating **every** conversation.
  The hook therefore catches everything on the routing path; the only failure
  it surfaces is "this matched a project but its worktree could not be made".
- Hook budgets: 30s for `new-conversation` (chained ≤12s, worktree ≤15s),
  2s for `status-bar` (`git branch --show-current` only).
- The `title` field of the new-conversation API needs a project; the hook
  doesn't rely on it (the worktree is named after the conversation id).
- Hooks are symlinks into this checkout, so `git pull` updates them live.

## Testing

```sh
python3 devvm/tests/smoke.py
```

Runs entirely under a temporary `HOME` with fixture upstream repos, a fake
"other tool" owning the hooks dir, and a private
`shelley -disable-llm-integration -predictable-only … serve -listen-unix`
instance. Covers install, conflict reporting, `--compose`, idempotence (with
work in progress), concurrent `POST /api/conversations/new`, isolation,
non-`main` default branches, `add`, and `refresh`. It never touches the real
`~/.config/shelley`, `~/dev`, or `/usr/local/bin` (`DEVVM_BIN_DIR` redirects
the binaries).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `<repo>: …` conversation stayed in its original cwd | `ls -l ~/.config/shelley/hooks`: is `new-conversation` our link? Is `~/dev/repos/<repo>/.git` there? |
| Every new conversation fails | Run the hook by hand: `echo '{"prompt":"hi","cwd":"/tmp","readonly":{"conversation_id":"t"}}' \| ~/.config/shelley/hooks/new-conversation` |
| install.sh exits 3 | Read the CONFLICT lines; re-run with `--compose` for hooks, or resolve by hand. |
| `dev-worktree refresh`: must be on main / has local changes | Move the edits out of the main clone into a worktree branch. |
| Clone fails for a private repo | `gh auth login && gh auth setup-git`, then re-run install.sh. |

## Uninstall

```sh
rm ~/.config/shelley/hooks/{new-conversation,status-bar} /usr/local/bin/dev-worktree ~/dev/AGENTS.md
# restore chained hooks: mv ~/.config/shelley/hooks/X.chained ~/.config/shelley/hooks/X
# and drop the "<!-- devvm -->" line from ~/.config/shelley/AGENTS.md
```

Clones and worktrees in `~/dev` are yours; delete them by hand if wanted.

## What's in this folder

- `install.sh` — idempotent installer (see [repo conventions](../AGENTS.md)).
- `devvm.skill.md` — Shelley skill file, auto-registered by `install.sh`.
- `bin/dev-worktree` — the worktree helper.
- `hooks/new-conversation`, `hooks/status-bar` — Shelley hooks; `lib/devvm_hooks.py` — shared code.
- `AGENTS.md` — agent workflow guidance, linked to `~/dev/AGENTS.md`.
- `tests/smoke.py` — end-to-end test.
