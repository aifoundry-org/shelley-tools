#!/usr/bin/env bash
# devvm installer: a parallel-worktree development VM for Shelley.
#
#   ./install.sh [--compose] [--file FILE] [URL | NAME=URL]...
#
# 1. Clones each repo (default branch) into ~/dev/repos/<name>; existing clones are
#    never touched. Repos given here are recorded in ~/dev/repos.txt, which is re-read
#    on every run (so a bare ./install.sh re-applies everything).
# 2. Links dev-worktree (and /headless-shell/headless-shell, if present) into
#    /usr/local/bin (sudo-aware).
# 3. Links the new-conversation and status-bar hooks into ~/.config/shelley/hooks.
#    Never clobbers a foreign hook: reports a conflict, or with --compose chains it
#    (the foreign hook keeps running first, as <hook>.chained).
# 4. Installs agent guidance (~/dev/AGENTS.md + a pointer in ~/.config/shelley/AGENTS.md).
# 5. Registers the Shelley skill.
#
# Idempotent. Exit status: 0 ok, 1 errors (e.g. a clone failed), 3 unresolved conflicts.
# Test knobs: DEVVM_BIN_DIR (default /usr/local/bin), DEVVM_HEADLESS_SHELL.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
TOOL="$(basename "$HERE")"
DEV="$HOME/dev"
REPOS_TXT="$DEV/repos.txt"
SHELLEY_DIR="$HOME/.config/shelley"
HOOKS="$SHELLEY_DIR/hooks"
BIN_DIR="${DEVVM_BIN_DIR:-/usr/local/bin}"
HEADLESS="${DEVVM_HEADLESS_SHELL:-/headless-shell/headless-shell}"
MARKER="<!-- devvm -->"

compose=0
files=()
args=()
while (($#)); do
  case $1 in
    --compose) compose=1 ;;
    --file) files+=("${2:?--file needs a path}"); shift ;;
    -h|--help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "unknown option $1" >&2; exit 2 ;;
    *) args+=("$1") ;;
  esac
  shift
done

conflicts=0
errors=0
say() { printf '  %s\n' "$*"; }
conflict() { printf '  CONFLICT: %s\n' "$*"; conflicts=$((conflicts + 1)); }
error() { printf '  ERROR: %s\n' "$*"; errors=$((errors + 1)); }
same() { [[ -e $1 && $(readlink -f "$1") == $(readlink -f "$2") ]]; }

# -- 0. dependencies ---------------------------------------------------------
for cmd in git python3 flock; do
  command -v "$cmd" >/dev/null || { echo "devvm needs $cmd" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "devvm needs python3 >= 3.9" >&2; exit 1; }
chmod +x "$HERE/bin/dev-worktree" "$HERE/hooks/"*

# -- 1. repos ----------------------------------------------------------------
echo "repos ($DEV/repos):"
mkdir -p "$DEV/repos" "$DEV/worktrees"
touch "$REPOS_TXT"
# "NAME=URL" or "URL" -> "NAME URL"
parse() {
  local spec=$1 name url
  if [[ $spec =~ ^([A-Za-z0-9][A-Za-z0-9._-]*)=(.+)$ ]]; then
    name=${BASH_REMATCH[1]} url=${BASH_REMATCH[2]}
  else
    url=$spec name=${spec%/}; name=${name##*/}; name=${name##*:}; name=${name%.git}
  fi
  [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ && $name != *.lock ]] || return 1
  printf '%s %s\n' "$name" "$url"
}
entries() { grep -vE '^[[:space:]]*(#|$)' "$1" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' || true; }
recorded() { # is repo NAME already listed in repos.txt?
  local l p
  while IFS= read -r l; do
    p=$(parse "$l") && [[ ${p%% *} == "$1" ]] && return 0
  done < <(entries "$REPOS_TXT")
  return 1
}
specs=()
while IFS= read -r line; do specs+=("$line"); done < <(entries "$REPOS_TXT")
for f in "${files[@]}"; do
  while IFS= read -r line; do specs+=("$line"); done < <(entries "$f")
done
specs+=("${args[@]}")
declare -A seen=()
for spec in "${specs[@]}"; do
  if ! parsed=$(parse "$spec"); then error "cannot derive a repo name from '$spec' (use NAME=URL)"; continue; fi
  read -r name url <<<"$parsed"
  if [[ -n ${seen[$name]:-} ]]; then
    # First entry wins (repos.txt, then --file, then args); say so if they disagree.
    [[ ${seen[$name]} == "$url" ]] || conflict "$name: ignoring $url; already listed as ${seen[$name]} (edit $REPOS_TXT to change it)"
    continue
  fi
  seen[$name]=$url
  dest="$DEV/repos/$name"
  # Record new repos so later runs (and new VMs from a copied repos.txt) reproduce them.
  if ! recorded "$name"; then
    if [[ $(parse "$url" 2>/dev/null) == "$name $url" ]]; then echo "$url"; else echo "$name=$url"; fi >>"$REPOS_TXT"
  fi
  if [[ -d $dest/.git ]]; then
    have=$(git -C "$dest" remote get-url origin 2>/dev/null || true)
    if [[ $have == "$url" ]]; then say "$name: present"; else say "$name: present (origin is '$have', not '$url'; left alone)"; fi
  elif [[ -e $dest || -L $dest ]]; then
    conflict "$dest exists but is not a git clone; left alone"
  elif GIT_TERMINAL_PROMPT=0 git clone -q -- "$url" "$dest"; then
    say "$name: cloned $url ($(git -C "$dest" branch --show-current))"
  else
    rm -rf -- "$dest"
    error "$name: git clone $url failed"
  fi
done
((${#seen[@]})) || say "(none yet — add one with: $HERE/install.sh <git-url>)"

# -- 2. binaries -------------------------------------------------------------
echo "binaries ($BIN_DIR):"
link_bin() { # link_bin SRC NAME
  local src=$1 dst="$BIN_DIR/$2" sudo=
  if same "$dst" "$src"; then say "$2: already linked"; return; fi
  if [[ -e $dst || -L $dst ]]; then conflict "$dst exists and is not ours; left alone"; return; fi
  mkdir -p "$BIN_DIR" 2>/dev/null || true
  [[ -w $BIN_DIR ]] || sudo=sudo
  if [[ -n $sudo ]] && ! sudo -n true 2>/dev/null; then
    say "NOTE: run: sudo ln -s $src $dst"; return
  fi
  $sudo mkdir -p "$BIN_DIR" && $sudo ln -s "$src" "$dst" && say "$2: linked -> $src"
}
link_bin "$HERE/bin/dev-worktree" dev-worktree
if [[ -x $HEADLESS ]]; then
  # Projects' chromedp/browser tests look for headless-shell on PATH.
  if [[ ! -e $BIN_DIR/headless-shell ]] && found=$(command -v headless-shell); then
    say "headless-shell: already on PATH ($found)"
  else
    link_bin "$HEADLESS" headless-shell
  fi
fi

# -- 3. Shelley hooks ----------------------------------------------------------
echo "hooks ($HOOKS):"
hooks_ok=1
if [[ -L $HOOKS ]]; then
  # e.g. shelley-tools/hooks links the whole directory into its checkout. Never write
  # into another tool's checkout; --compose turns it into a real dir of per-file links.
  real=$(readlink -f "$HOOKS")
  if ((compose)) && [[ -d $real ]]; then
    tmp="$HOOKS.devvm-tmp.$$"
    mkdir "$tmp"
    for e in "$real"/* "$real"/.[!.]*; do [[ -e $e ]] && ln -s "$e" "$tmp/${e##*/}"; done
    echo "$real" >"$tmp/.devvm-was-link-to"
    rm "$HOOKS" && mv "$tmp" "$HOOKS"
    say "replaced dir symlink -> $real with a real dir of per-entry links (see .devvm-was-link-to)"
  else
    conflict "$HOOKS is a symlink to $real (another tool's checkout); re-run with --compose to chain its hooks"
    hooks_ok=0
  fi
fi
if ((hooks_ok)) && [[ -f $HOOKS/.devvm-was-link-to ]]; then
  # Keep mirroring entries the other tool adds later (e.g. new slash commands).
  real=$(<"$HOOKS/.devvm-was-link-to")
  for e in "$real"/* "$real"/.[!.]*; do
    n=${e##*/}
    [[ -e $e && ! -e $HOOKS/$n && ! -L $HOOKS/$n && $n != new-conversation && $n != status-bar ]] || continue
    ln -s "$e" "$HOOKS/$n" && say "$n: mirrored from $real"
  done
fi
if ((hooks_ok)); then
  mkdir -p "$HOOKS"
  for h in new-conversation status-bar; do
    src="$HERE/hooks/$h" dst="$HOOKS/$h"
    if same "$dst" "$src"; then say "$h: already linked"; continue; fi
    if [[ ! -e $dst && ! -L $dst ]]; then ln -s "$src" "$dst"; say "$h: linked"; continue; fi
    if ! ((compose)); then conflict "$dst exists ($(readlink -f "$dst")); re-run with --compose to chain it"; continue; fi
    if [[ -e $dst.chained || -L $dst.chained ]]; then conflict "$dst and $dst.chained both exist; resolve by hand"; continue; fi
    mv "$dst" "$dst.chained"
    ln -s "$src" "$dst"
    say "$h: linked; previous hook chained as $h.chained (runs first)"
  done
fi

# -- 4. agent guidance -------------------------------------------------------
echo "guidance:"
if same "$DEV/AGENTS.md" "$HERE/AGENTS.md"; then say "$DEV/AGENTS.md: already linked"
elif [[ ! -e $DEV/AGENTS.md && ! -L $DEV/AGENTS.md ]]; then ln -s "$HERE/AGENTS.md" "$DEV/AGENTS.md"; say "$DEV/AGENTS.md: linked"
else say "$DEV/AGENTS.md exists and is not ours; left alone (compare with $HERE/AGENTS.md)"
fi
mkdir -p "$SHELLEY_DIR"
python3 - "$SHELLEY_DIR/AGENTS.md" "$DEV" "$MARKER" <<'PY'
import sys
from pathlib import Path
path, dev, marker = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
names = sorted(p.parent.name for p in (dev / "repos").glob("*/.git"))
which = ", ".join(names) if names else "the projects"
line = (f"For work on {which} (git clones in ~/dev/repos/), read ~/dev/AGENTS.md "
        f"(parallel-worktree workflow). {marker}")
lines = path.read_text().splitlines() if path.exists() else []
if any("dev/AGENTS.md" in l and marker not in l for l in lines):
    print(f"  {path}: already points at ~/dev/AGENTS.md (hand-written line kept)")
    sys.exit()
kept = [l for l in lines if marker not in l]
if kept + [line] != lines:
    if kept and kept[-1].strip():
        kept.append("")
    path.write_text("\n".join(kept + [line]) + "\n")
    print(f"  {path}: pointer updated ({which})")
else:
    print(f"  {path}: pointer up to date")
PY

# -- 5. Shelley skill registration ---------------------------------------------
SKILL_SRC="$HERE/${TOOL}.skill.md"
if [[ -f $SKILL_SRC ]] && command -v shelley >/dev/null 2>&1; then
  mkdir -p "$SHELLEY_DIR/$TOOL"
  cp "$SKILL_SRC" "$SHELLEY_DIR/$TOOL/SKILL.md"
  echo "registered Shelley skill '$TOOL' at $SHELLEY_DIR/$TOOL/SKILL.md"
fi

# -- 6. next steps -----------------------------------------------------------
cat <<EOF

devvm installed. Start a conversation with "<repo>: <task>" to get its own worktree.
Add a repo later: dev-worktree add <git-url>   (or: $HERE/install.sh <git-url>)
Private repos: clone over HTTPS needs credentials (e.g. gh auth login; gh auth setup-git).
EOF
if ((conflicts)); then echo "$conflicts conflict(s) above were left untouched."; fi
if ((errors)); then exit 1; fi
if ((conflicts)); then exit 3; fi
