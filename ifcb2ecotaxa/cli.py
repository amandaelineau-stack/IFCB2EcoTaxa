"""The `ifcb2ecotaxa` command: `ifcb2ecotaxa <script> [options]` runs scripts/<script>.py, `ifcb2ecotaxa app` the app.

shortcut: works from a clone installed with `pip install -e .` (the scripts, pages and data/ stay in the clone);
a plain `pip install` would also need them inside the package and metadata_columns.csv in a user folder."""
import runpy
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"


def commands():
    return sorted(p.stem.replace("_", "-") for p in SCRIPTS.glob("*.py"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: ifcb2ecotaxa <command> [options]   (ifcb2ecotaxa <command> --help for its options)\n\n"
              "commands:\n  app\n  " + "\n  ".join(commands()))
        return 0
    name, rest = argv[0], argv[1:]
    if name == "app":
        return subprocess.call([sys.executable, "-m", "streamlit", "run", str(REPO / "app.py"), *rest], cwd=REPO)
    script = SCRIPTS / (name.replace("-", "_") + ".py")
    if not script.is_file():
        print(f"Unknown command: {name}. Commands: app, " + ", ".join(commands()), file=sys.stderr)
        return 2
    sys.argv = [str(script), *rest]
    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
