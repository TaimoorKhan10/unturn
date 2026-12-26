# Unturn

Undo one coding agent turn and keep your later edits in the same file. Unturn generates a patch you can inspect before applying it.

![Search example showing how the limit is restored while timeout and query edits survive](demo.gif)

## Try it in 15 seconds

With Git and Python 3.10+ installed, run this from a terminal. No packages, accounts or model calls.

```sh
git clone https://github.com/TaimoorKhan10/unturn.git
cd unturn
python demo.py
```

The demo uses a temporary Git repository. You raise a timeout, a simulated agent changes the result limit from 10 to 500, then you add `query.strip()`. The demo checks the patch, applies it there and verifies the resulting bytes and Git index.

## Use it on a task

Keep the cloned folder alongside your project. From **your project's root**, name the turn and list the tracked files you want to protect. Replace the example paths with your own.

```sh
python ../unturn/unturn.py before tune src/search.py tests/test_search.py
# Let the agent work. When it stops, capture the result before editing further.
python ../unturn/unturn.py after tune
```

Keep working. If you later want to remove that turn, generate and inspect its inverse:

```sh
python ../unturn/unturn.py undo tune -o undo.patch
git apply --stat undo.patch
git apply --check undo.patch
```

Read the actual patch in your editor. If it looks right, run `git apply undo.patch`. This changes the working tree only. To undo just one file, use `python ../unturn/unturn.py undo tune src/search.py -o search.patch`. Omit `-o` to print the patch.

## What gets undone?

The interval between `before` and `after` defines the turn. **Every edit inside that window counts**, including edits by you, shell commands or a second agent. Unturn cannot reconstruct an uncaptured turn or infer authorship. Use separate turns for separate tasks.

Unturn uses Git's three-way merge with the end of the turn as the base, your current file on one side and the pre-turn file on the other. It checks the combined patch with `git apply --check` before emitting it. A merge conflict in any selected file stops the entire export. Request only the independent files or reconcile the conflict manually. A clean text merge can still change behavior. Review the patch and run your tests.

- The baseline includes unstaged edits. Unturn leaves commits, branches and the staging area alone. If the agent staged changes, review those separately.
- Use existing tracked UTF-8 files up to 2 MiB each. Paths support ASCII letters, digits, spaces within names, underscores, dots, dashes and forward slashes. Quote paths with spaces. No additions, deletions, renames, symlinks or permission changes.
- Run in a trusted checkout with editing paused during capture. Avoid custom Git filters or line-ending conversions. Use a fresh turn name and output filename each time.
- Snapshots contain full plaintext copies of selected files in the worktree's Git directory under `unturn/`. To locate them run `git rev-parse --git-path unturn`. Remove the turn's `.before.json` and `.after.json` files when done. Patches can contain sensitive text too. Keep them private and out of commits.
- No session logs, hooks, background processes or model access required. The tool only inspects the files you select and local Git metadata.

## Verify

Run `python -m unittest -v` from this repository. The integration tests exercise real Git worktrees, including conflicting changes, selective undo, staged content and missing final newlines.
