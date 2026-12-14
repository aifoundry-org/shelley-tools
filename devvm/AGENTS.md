# Development layout on this VM (shelley-tools/devvm)

- Main clones (stay on their default branch, usually `main`; never edit or commit there):
  `~/dev/repos/<repo>`. Any git clone in `~/dev/repos/` is a project; `ls ~/dev/repos` lists them.
- Per-conversation worktrees: `~/dev/worktrees/<repo>/<conversation-id>` on branch `dev/<conversation-id>`.
- A new conversation gets its worktree automatically when its first message starts with `<repo>:`
  (case-insensitive, e.g. `myproject: fix the login bug`), or when it is started in a directory under
  `~/dev/repos/<repo>` or `~/dev/worktrees/<repo>`. Subagents stay in their parent's directory.
  If you find yourself in a main clone anyway, make a worktree: `dev-worktree new <repo> <name>`.
- Manual: `dev-worktree new <repo> <name>`, `dev-worktree list`, `dev-worktree refresh <repo>`
  (fast-forwards the main clone from origin; existing worktrees keep their base),
  `dev-worktree add <git-url>` (clone another project).
- Rename your branch freely (`git branch -m dev/<id> fix/whatever`). Commit on your branch;
  never commit to or check out the default branch in a worktree (it is checked out in the main clone).
- To start from the newest default branch: `dev-worktree refresh <repo>`, then `git rebase main` in the worktree.
- Remove finished work: `git -C ~/dev/repos/<repo> worktree remove <path>`, then delete the branch.
- Parallel servers: other conversations run at the same time. Use a unique port/socket/db/tmp dir per
  worktree (e.g. `/tmp/<id>.db`, port 8100+). Never kill or restart shared system services (including
  the `shelley` service that runs you); run your own binaries instead.
- Chrome for browser tests: `headless-shell` is on PATH when the VM image ships it.
- Each repo's own AGENTS.md has the project rules; read it before editing.
