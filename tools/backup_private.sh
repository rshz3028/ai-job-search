#!/usr/bin/env bash
# Back up the WHOLE workspace, personal files included (CVs, letters, tracker,
# jobs.db, user/ (profile, rules), Claude memory), to a PRIVATE GitHub repo.
#
#   bash tools/backup_private.sh ["commit message"]
#
# The public fork (origin) never sees these files: on the original machine the
# backup uses its own git dir next to the project, so `git push` in the project
# cannot leak them. On a device that cloned the private repo directly, the
# project's own .git is the backup and the script just force-adds and pushes.
# Passwords are not in the workspace (Windows Credential Manager), so none are uploaded.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
# The private repo URL: $BACKUP_REMOTE, else settings.backup_remote in user/profile.json.
REMOTE="${BACKUP_REMOTE:-$(python "$ROOT/tools/user_profile.py" get settings.backup_remote 2>/dev/null || true)}"
REMOTE="${REMOTE//\"/}"
if [ -z "$REMOTE" ]; then
  echo "Set the private repo first: python tools/user_profile.py set settings.backup_remote https://github.com/<you>/<private-repo>.git" >&2
  exit 1
fi
SIDE_GIT="${BACKUP_GIT_DIR:-$ROOT/../ai-job-search-backup.git}"
MSG="${1:-Backup $(date '+%Y-%m-%d %H:%M')}"

if [ -d "$SIDE_GIT" ]; then
  g() { git --git-dir="$SIDE_GIT" --work-tree="$ROOT" "$@"; }
elif git -C "$ROOT" remote get-url origin 2>/dev/null | grep -q "ai-job-search-private"; then
  g() { git -C "$ROOT" "$@"; }            # this checkout IS the private repo
else
  echo "No backup repo found. First run on this machine: create it from the public history" >&2
  git init -q --bare "$SIDE_GIT"
  git --git-dir="$SIDE_GIT" fetch -q "$ROOT" HEAD:refs/heads/main
  git --git-dir="$SIDE_GIT" symbolic-ref HEAD refs/heads/main
  git --git-dir="$SIDE_GIT" remote add origin "$REMOTE"
  g() { git --git-dir="$SIDE_GIT" --work-tree="$ROOT" "$@"; }
  g reset -q                               # index = public history, working tree untouched
fi

# Claude Code memory lives outside the project: copy it in so it travels too.
# Claude Code names the project folder after the path: D:/dev/x -> D--dev-x.
SLUG=$( (cd "$ROOT" && (pwd -W 2>/dev/null || pwd)) | sed 's#[:/]#-#g')
MEM="${CLAUDE_MEMORY_DIR:-$HOME/.claude/projects/$SLUG/memory}"
if [ -d "$MEM" ]; then
  mkdir -p "$ROOT/claude_memory"
  cp -f "$MEM"/*.md "$ROOT/claude_memory/" 2>/dev/null || true
fi

# -f adds gitignored personal files; caches and dependencies stay out.
g add -A -f -- . \
  ':(exclude,glob)**/node_modules/**' \
  ':(exclude,glob)**/__pycache__/**' \
  ':(exclude,glob)**/*.pyc' \
  ':(exclude,glob)**/.venv/**' \
  ':(exclude,glob)**/venv/**' \
  ':(exclude,glob)**/.env' \
  ':(exclude,glob)**/.env.*' \
  ':(exclude,glob).agents/usage/**'

if g diff --cached --quiet; then
  echo "Nothing new to back up."
else
  g -c core.safecrlf=false commit -q -m "$MSG"
  echo "Committed: $MSG"
fi
g -c http.postBuffer=524288000 push -q origin HEAD:main
echo "Pushed to $REMOTE"
