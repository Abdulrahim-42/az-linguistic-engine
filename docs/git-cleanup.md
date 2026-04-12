# Git Cleanup Guide

## Goal
Clean old tracked files from git so the repository matches the rebuilt project structure.

This guide is written to be safe and predictable.
It does not require advanced git knowledge.

## Important Note
`.gitignore` only affects new untracked files.

If a file was already tracked by git in the past, it can still appear in `git status`.
That is why cleanup is needed.

## What We Want
After cleanup:
- old deleted legacy files should no longer confuse the repository
- runtime files should stay ignored
- the repo should reflect only the new clean structure

## Safe Cleanup Order

### Step 1. Check Current State
Run:

```powershell
git status --short
```

This shows what git still thinks changed.

### Step 2. Confirm `.gitignore` Is Ready
Already done in this project.

Protected now:
- virtual environments
- cache
- runtime audio
- dataset runtime files
- temp folders

### Step 3. Stage The Intended Cleanup
Run:

```powershell
git add -A
```

Why:
- it stages deletions of old legacy files
- it stages the new clean structure
- it stages `.gitignore`, scripts, docs, and refactors

### Step 4. Inspect What Will Be Committed
Run:

```powershell
git status
```

Then optionally:

```powershell
git diff --cached --stat
```

This is the most important review step.

### Step 5. Commit The Cleanup
Run:

```powershell
git commit -m "Restructure project into unified Azerbaijani speech system"
```

## If You Want Smaller Commits
You can split cleanup into 3 commits:

### Commit A
Structure cleanup

Suggested message:

```powershell
git commit -m "Clean legacy project structure"
```

### Commit B
Unified bot and ML engine architecture

Suggested message:

```powershell
git commit -m "Add unified Telegram bot and ML engine structure"
```

### Commit C
Docs, scripts, and gitignore

Suggested message:

```powershell
git commit -m "Add docs, run scripts, and ignore rules"
```

## If `git status` Still Looks Noisy
That usually means:
- old tracked files are still staged as deletions
- or generated files were tracked long ago

That is normal during the cleanup commit.

If the files are truly legacy and already removed from disk, it is okay that they appear as deleted before commit.

## What Not To Do
- do not run `git reset --hard`
- do not run destructive checkout commands
- do not delete `.git` metadata

## Recommended Path For This Project
Use one single cleanup commit first.

Recommended commands:

```powershell
git status --short
git add -A
git status
git diff --cached --stat
git commit -m "Restructure project into unified Azerbaijani speech system"
```

## After Commit
Run:

```powershell
git status
```

Expected result:

```text
working tree clean
```
