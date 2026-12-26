"""Exercise Unturn in a disposable repository. No network or model required."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().with_name("unturn.py")


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def run(*args):
            return subprocess.check_output(args, cwd=root, env=env)

        path = root / "search.py"
        run("git", "init", "-q")
        run("git", "config", "core.autocrlf", "false")
        source = b'LIMIT = 10\nTIMEOUT = 30\n\n\ndef search(index, query):\n    return index.find(query,\n                      limit=LIMIT, timeout=TIMEOUT)\n'
        path.write_bytes(source)
        run("git", "add", "search.py")
        baseline = source.replace(b"30", b"60")
        path.write_bytes(baseline)
        run(sys.executable, CLI, "before", "tune", "search.py")
        agent = baseline.replace(b"10", b"500")
        path.write_bytes(agent)
        run(sys.executable, CLI, "after", "tune")
        path.write_bytes(agent.replace(b"find(query,", b"find(query.strip(),"))
        patch = run(sys.executable, CLI, "undo", "tune", "-o", "undo.patch")
        print(patch.decode().strip())
        print((root / "undo.patch").read_text())
        run("git", "apply", "undo.patch")
        if path.read_bytes() != baseline.replace(b"find(query,", b"find(query.strip(),"):
            raise RuntimeError("unexpected result")
        if run("git", "show", ":search.py") != source:
            raise RuntimeError("index changed")
        print("Restored LIMIT = 10. Kept TIMEOUT = 60 and query.strip(). Index unchanged.")


if __name__ == "__main__":
    main()
