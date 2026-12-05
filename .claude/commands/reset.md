# /reset - Reset Candidate Profile Data

Resets the user's data so they can start again with `/setup`. **Destructive:** nothing is changed until the user
types `RESET`. Follow the steps in order.

---

## Step 0: Parse Scope from Arguments

Check `$ARGUMENTS` for a scope keyword:

- `profile` — the user layer: `user/profile.json` (facts, screening answers, CV header entries, guides),
  `user/rules.json`, `user/CLAUDE.md` and `user/tracks/` (backed up first)
- `documents` — deletes user-provided files from the `documents/` folder only
- `all` — both of the above

No recognised keyword: ask which of `profile`, `documents` or `all`, with one line on each, and wait.

---

## Step 1: Show Exactly What Will Be Cleared

### If scope includes `profile`:

Read the current state of these files and report whether each has content (`python tools/user_profile.py show
identity`, `ls user/tracks/`):

- `user/profile.json`
- `user/rules.json`
- `user/CLAUDE.md`
- `user/tracks/<name>.json` (every track of the user's own)

This list must stay in step with what `/setup` writes in Step 3: every file it writes is reset here.

Present as:

```
## Profile reset will clear:

- user/profile.json — [name on file / example profile]
  Facts, languages, projects and CV modules, screening answers, CV header entries, pitch lines and your guides
  (behavior, writing, evaluation, cv, letter, interview). Replaced by the example profile.
- user/rules.json — [N rules] Replaced by the example rules.
- user/CLAUDE.md — [N lines] Replaced by the example file.
- user/tracks/<name>.json — [list, or "none"] Removed; the example tracks run until /new-track.

Everything above is first copied to backups/user-<time>/ (gitignored).

The following files are NOT touched:
  - the engine (tools/, .claude/skills/, templates/, config/)
  - passwords in the keyring (portal and IMAP)
  - the tracker (job_search_tracker.csv, trackers/) and the job database (data/jobs.db)
```

### If scope includes `documents`:

Use Glob to list all files present in `documents/cv/`, `documents/linkedin/`, `documents/diplomas/`, `documents/references/`, `documents/projects/`, `documents/postings/`, and `documents/applications/`.

Include nested and hidden user entries in the inventory. Each subfolder's tracked `.gitkeep` is a scaffold placeholder: exclude it from the deletion list and from the empty/non-empty decision, and preserve it.

Present as:

```
## Documents reset will delete:

documents/cv/
  - [filename] or "(empty)"

documents/linkedin/
  - [filename] or "(empty)"

documents/diplomas/
  - [filename] or "(empty)"

documents/references/
  - [filename] or "(empty)"

documents/projects/
  - [filename] or "(empty)"

documents/postings/
  - [filename] or "(empty)"

documents/applications/
  - [subfolder/filename] or "(empty)"

documents/README.md — NOT deleted (instructions file)
```

If all document subfolders are already empty, state "All document subfolders are already empty — nothing to delete." and skip the confirmation step for this scope.

---

---

## Step 2: Require Explicit Confirmation

Present the confirmation prompt:

> **This cannot be undone.**
>
> Type **`RESET`** (all caps) to confirm, or anything else to cancel.

Wait for the user's response.

- If the user types exactly `RESET`: proceed to Step 3.
- If the user types anything else: abort and tell them "Reset cancelled. Nothing was changed."

---

## Step 3: Execute the Reset

### Profile reset

Run `python tools/bootstrap.py reset`. It copies `user/` to `backups/user-<time>/`, then recreates `user/` from
`user.example/` (`profile.json`, `rules.json`, `CLAUDE.md`; no tracks). Report the backup path it prints. Passwords
stay in the keyring: if the user wants them gone too, they remove them in the OS credential manager.

### Documents reset

For each non-empty document subfolder, delete all user entries, including nested folders and hidden files. Preserve the seven top-level subfolders, their `.gitkeep` placeholders, and `documents/README.md`. Run the following block only after the confirmation above. It is POSIX shell on purpose: the Bash tool runs whatever shell the user has, which is zsh on macOS, and a bash-only builtin such as `shopt` fails there with `command not found` before anything is deleted. `find` lists hidden entries and nested folders without any glob setting. If `documents/` or any of its seven roots is a symbolic link, stop before deleting anything and ask the user to replace that linked root with a local document folder.

```bash
(
  set -e
  for directory in documents documents/cv documents/linkedin documents/diplomas documents/references documents/projects documents/postings documents/applications; do
    if [ -L "$directory" ]; then
      printf 'Reset stopped: %s is a symbolic link.\n' "$directory" >&2
      exit 1
    fi
  done
  for directory in documents/cv documents/linkedin documents/diplomas documents/references documents/projects documents/postings documents/applications; do
    [ -d "$directory" ] || continue
    find "$directory" -mindepth 1 -maxdepth 1 ! -name .gitkeep -exec rm -rf -- {} +
  done
)
```

---

---

## Step 4: Confirm What Was Done and Next Steps

```
## Reset complete

### Cleared
[each file or folder actually cleared, and the backup path]

### Unchanged
[anything already empty or intentionally preserved]
```

- **Profile reset:** "Your profile is back to the example. Run `/setup` to fill it (it reads `documents/` if you
  have files there), then `/new-track`. Your old profile is in `backups/user-<time>/`."
- **Documents reset:** "Your documents are cleared; the folders, `.gitkeep` placeholders and `documents/README.md`
  are kept. Add your career documents and run `/setup`."
- **Both:** both lines.
