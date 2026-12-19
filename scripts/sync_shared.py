"""Copy shared/notes into the runtime, which is deployed without this repository."""

import shutil
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "shared/notes"
TARGET = Path(__file__).resolve().parents[2] / "studyCoreRuntime/app/agent/studycore_runtime/notes"


def files(root):
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store"
    }


def main():
    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.copytree(SOURCE, TARGET, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    print(f"Copied {len(files(TARGET))} files to {TARGET}")


if __name__ == "__main__":
    main()
