"""Build a reviewable patch that removes one editing interval from tracked text files."""
import argparse
import difflib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

LIMIT = 2 * 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", *args])


def validate(path):
    if (not re.fullmatch(r"[A-Za-z0-9_. /-]+", path)
            or any(part in ("", ".", "..") or part.lower() == ".git"
                   or part.strip() != part for part in path.split("/"))):
        raise ValueError(f"expected a simple repo-relative file path: {path!r}")
    item = Path(path)
    if any(p.is_symlink() for p in (item, *item.parents)) or not item.is_file():
        raise ValueError(f"{path}: need an existing regular file without symlinks")
    return item


def capture(paths):
    result = {}
    for path in paths:
        item = validate(path)
        if git("--literal-pathspecs", "ls-files", "-z", "--", path) != os.fsencode(path) + b"\0":
            raise ValueError(f"{path}: need one tracked, unconflicted file")
        with item.open("rb") as f:
            data = f.read(LIMIT + 1)
        if len(data) > LIMIT or b"\0" in data or b"\r" in data.replace(b"\r\n", b""):
            raise ValueError(f"{path}: expected UTF-8 text up to 2 MiB with LF or CRLF")
        result[path] = data.decode("utf-8")
    return result


def write_new(path, data):
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(data)


def snapshot(state, paths):
    write_new(state, json.dumps(capture(paths), ensure_ascii=False).encode())


def read(state):
    if state.is_symlink():
        raise ValueError("refusing a symlinked snapshot")
    return json.loads(state.read_bytes())


def reverse(path, before, after, current):
    if current == after:
        return before
    if before == after or current == before:
        return current
    # Treat the end of the turn as the common base. Preserve later edits on our side.
    with tempfile.TemporaryDirectory() as folder:
        inputs = []
        for name, data in zip(("current", "after", "before"), (current, after, before)):
            item = Path(folder) / name
            item.write_bytes(data.encode())
            inputs.append(str(item))
        proc = subprocess.run(["git", "merge-file", "-p", *inputs], stdout=subprocess.PIPE)
        if proc.returncode:
            raise ValueError(f"{path}: overlapping changes or merge failure. No patch written.")
        return proc.stdout.decode()


def lines(text):
    # Split only on LF, leaving CRLF and a missing final newline intact.
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


def diff(path, current, target):
    if current == target:
        return ""
    chunks = difflib.unified_diff(lines(current), lines(target), "a/" + path, "b/" + path,
                                  fromfiledate="(current)", tofiledate="(proposed)")
    return "".join(s if s.endswith("\n") else s + "\n\\ No newline at end of file\n"
                   for s in chunks)


def run(args):
    if git("rev-parse", "--show-prefix").strip() or git("rev-parse", "--is-inside-work-tree").strip() != b"true":
        raise ValueError("run from the root of a Git working tree")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.name):
        raise ValueError("use a short name with letters, digits, underscores or hyphens")
    store = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir").rstrip(b"\r\n"))) / "unturn"
    if store.is_symlink():
        raise ValueError("refusing a symlinked snapshot directory")
    start = store / (args.name + ".before.json")
    end = store / (args.name + ".after.json")
    if args.action == "before":
        store.mkdir(mode=0o700, exist_ok=True)
        if end.exists():
            raise ValueError("turn name already used")
        snapshot(start, args.files)
        print(f"Saved baseline for {args.name}. Run after when editing stops.")
        return
    before = read(start)
    if args.action == "after":
        snapshot(end, before)
        print(f"Captured {args.name}. You can keep editing.")
        return
    after = read(end)
    selected = list(dict.fromkeys(args.files or before))
    if not set(selected) <= before.keys() or before.keys() != after.keys():
        raise ValueError("files must be present in both snapshots")
    current = capture(selected)
    patch = "".join(diff(p, current[p], reverse(p, before[p], after[p], current[p]))
                    for p in selected).encode()
    if not patch:
        print("Nothing to undo.", file=sys.stderr)
        return
    # Verify the complete patch against the working tree without applying it.
    subprocess.run(["git", "apply", "--check", "--whitespace=nowarn", "-"], input=patch, check=True)
    if args.output:
        write_new(args.output, patch)
        print(f"Wrote {args.output}. Review before applying.")
    else:
        sys.stdout.buffer.write(patch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for command in ("before", "after", "undo"):
        sub = commands.add_parser(command)
        sub.add_argument("name")
        if command == "before":
            sub.add_argument("files", nargs="+")
        elif command == "undo":
            sub.add_argument("files", nargs="*", help="restrict to selected paths")
            sub.add_argument("-o", "--output", help="new patch file (default: stdout)")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
