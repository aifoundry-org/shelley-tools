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

## For agents: setting up a VM with devvm

If a user asks you to set up this VM for their projects with devvm:

1. Get the list of repo URLs from the user. Ask for a name (`NAME=URL`) only if two
   repos would get the same name or a name would be awkward to type as a prompt prefix.
2. Clone shelley-tools anywhere that isn't `~/dev/repos` (e.g. `~/dev/shelley-tools`) and
   run `devvm/install.sh <URL | NAME=URL>...`. Read its output.
3. Act on the exit status ([below](#exit-status)):
   - `0`: done. Tell the user to start conversations with `<name>: <task>`.
   - `1`: an `ERROR:` line names the cause (usually a private repo without credentials:
     ask the user to run `gh auth login && gh auth setup-git`, then re-run).
   - `3`: `CONFLICT:` lines. For hook conflicts, explain that `--compose` keeps the existing
     hook and runs it first, and re-run with `--compose` if the user agrees. Never delete or
     overwrite the conflicting files yourself.
4. Check: `dev-worktree list`, `ls -l ~/.config/shelley/hooks`. Optionally run
   `python3 devvm/tests/smoke.py` (temp HOME only; safe on a live VM).
5. Later repos: `dev-worktree add <URL> [name]`.

Never test install.sh against the real HOME of a VM other conversations are using; the
smoke test shows how to run it under a temporary HOME.

## CLI reference: `install.sh`

```
install.sh [--compose] [--file FILE]... [URL | NAME=URL]...
install.sh -h | --help
```

Options and repo arguments can come in any order. Every run is idempotent.

### Repo arguments

Every non-option argument is one repo:

- **`URL`** — the name comes from the URL: trailing `/` dropped, the part after
  the last `/` or `:` kept, a trailing `.git` removed.

  | URL | Name |
  |---|---|
  | `https://github.com/me/app.git` | `app` |
  | `git@github.com:me/app.git` | `app` |
  | `https://gitlab.com/me/app/` | `app` |
  | `/srv/git/app` (local paths work) | `app` |

- **`NAME=URL`** — choose the name. `lib=https://github.com/me/other-lib.git` clones into
  `~/dev/repos/lib`. Use it for a shorter prompt prefix (`lib: …`), to avoid clashes
  (`me/utils` vs `team/utils`), or when the derived name is wrong. Text before `=` only
  counts as a name if it is a valid name; otherwise the whole argument is the URL.

Names must match `[A-Za-z0-9][A-Za-z0-9._-]*` and not end in `.lock`. The name is the
project's identity everywhere: `~/dev/repos/<name>`, `~/dev/worktrees/<name>/…`, the
`<name>:` prompt prefix (case-insensitive), the status bar, and `dev-worktree … <name>`.

Per repo:

| State of `~/dev/repos/<name>` | Action |
|---|---|
| missing | `git clone` (remote's default branch; `GIT_TERMINAL_PROMPT=0` so it fails instead of hanging). On failure the partial dir is removed → `ERROR`, exit 1 |
| a git clone | left alone, even if its `origin` differs (reported as `present (origin is …)`) |
| anything else | `CONFLICT`, left alone |

### `--file FILE`

Read more repos from `FILE` (repeatable). Same format as `~/dev/repos.txt`.

### `~/dev/repos.txt`

- One `URL` or `NAME=URL` per line; blank lines and `#` comments ignored; whitespace trimmed.
- Always read, so a bare `install.sh` re-applies every repo.
- Repos from arguments and `--file` are appended when their name isn't listed yet
  (as `URL` if the name derives from it, otherwise `NAME=URL`).
- Precedence: `repos.txt`, then `--file`s in order, then arguments; the first entry for a
  name wins. A later entry with the same name but a different URL is ignored and reported
  as a `CONFLICT` (exit 3). To change a repo's URL, edit `repos.txt` (and
  `git remote set-url` in the clone).
- Copy it to a new VM and run `install.sh --file repos.txt` to reproduce the set.

### `--compose`

Without it, existing hooks are never overwritten: a `CONFLICT` is reported (exit 3) and
everything else is still installed. With it, see
[Coexisting with other hook tools](#coexisting-with-other-hook-tools). Re-running with
`--compose` is harmless; devvm never chains its own hook.

### `-h`, `--help`

Print the summary from the top of the script.

### Environment variables (mainly for testing)

| Variable | Default | Effect |
|---|---|---|
| `DEVVM_BIN_DIR` | `/usr/local/bin` | Where `dev-worktree` and `headless-shell` are linked. `sudo` is used only if the dir isn't writable; if sudo needs a password, the `ln` command is printed instead. |
| `DEVVM_HEADLESS_SHELL` | `/headless-shell/headless-shell` | Chrome binary to link; only if it exists and no `headless-shell` is on `PATH` yet. |

### What else every run does

1. Links `dev-worktree` into the bin dir (`CONFLICT` if a different file has that name).
2. Links the `new-conversation` and `status-bar` hooks into `~/.config/shelley/hooks`.
3. Links `~/dev/AGENTS.md` to this folder's `AGENTS.md`, unless a different file is there.
4. Adds or updates one line ending in `<!-- devvm -->` in `~/.config/shelley/AGENTS.md`
   that lists the current repos. If a hand-written line already mentions
   `~/dev/AGENTS.md`, it is kept and nothing is added.
5. Copies `devvm.skill.md` to `~/.config/shelley/devvm/SKILL.md`, if `shelley` is installed.

### Exit status

| Code | Meaning |
|---|---|
| `0` | Everything succeeded |
| `1` | An error: failed clone, invalid name, or missing `git` / `python3` ≥ 3.9 / `flock` |
| `2` | Unknown option |
| `3` | Everything else finished; conflicts were left alone (see `CONFLICT:` lines) |

## CLI reference: `dev-worktree`

```
dev-worktree list [repo]
dev-worktree new <repo> <name>
dev-worktree refresh <repo>
dev-worktree add <git-url> [name]
```

- **`list [repo]`** — worktrees of one repo, or of all repos with their base branch.
- **`new <repo> <name>`** — creates `~/dev/worktrees/<repo>/<name>` on new branch
  `dev/<name>` from the main clone's base branch (`origin/HEAD`, e.g. `main` or `trunk`),
  and prints its path. `<name>`: `[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}`. Idempotent: an
  existing worktree of that repo on `dev/<name>` is reused; any other directory at that
  path is refused. Serialized per repo with `flock`, so concurrent calls are safe.
- **`refresh <repo>`** — fetches origin and fast-forwards the main clone (which must be on
  its base branch with no local changes). Existing worktrees keep their base; rebase them.
- **`add <git-url> [name]`** — runs `install.sh <git-url>` (or `install.sh name=<git-url>`).

Exit status 2 means bad usage or an unknown repo (the usage message lists the repos).

## Conversation routing

The `new-conversation` hook only routes top-level conversations (not subagents or
conversations with a `parent_id`) whose first message starts with `<repo>:`
(case-insensitive) or whose cwd is under `~/dev/repos/<repo>` or `~/dev/worktrees/<repo>`.
The conversation moves into `dev-worktree new <repo> <conversation-id>`. The prompt is kept
as typed. A prefix that isn't a repo (`note: …`) is ignored.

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
| install.sh exits 3 | Read the CONFLICT lines; re-run with `--compose` for hooks, edit `~/dev/repos.txt` for URL clashes, or resolve by hand. |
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
