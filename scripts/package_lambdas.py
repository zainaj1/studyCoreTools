"""Build Linux/Python 3.12 ZIP assets using wheels, without Docker or AWS calls."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL_NAMES = ("read_notes", "read_slide", "read_artifact", "save_artifact", "generate_pdf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", choices=TOOL_NAMES, help="Build only this Lambda")
    args = parser.parse_args()
    selected = (args.tool,) if args.tool else TOOL_NAMES
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="package-", dir=build) as temp:
        temporary = Path(temp)
        for extra in ("base", "pdf"):
            group = [name for name in selected if (name == "generate_pdf") == (extra == "pdf")]
            if not group:
                continue
            requirements = temporary / f"{extra}.txt"
            command = [
                "uv",
                "export",
                "--frozen",
                "--no-dev",
                "--no-emit-project",
                "--no-hashes",
                "--output-file",
                str(requirements),
            ]
            if extra == "pdf":
                command.extend(["--extra", "pdf"])
            subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            dependencies = temporary / extra
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--python-version",
                    "3.12",
                    "--python-platform",
                    "x86_64-manylinux_2_28",
                    "--only-binary",
                    ":all:",
                    "--target",
                    str(dependencies),
                    "--requirements",
                    str(requirements),
                ],
                check=True,
            )
            for name in group:
                asset = temporary / name
                shutil.copytree(dependencies, asset)
                shutil.copytree(
                    ROOT / "shared", asset / "shared", ignore=shutil.ignore_patterns("__pycache__")
                )
                (asset / "tools").mkdir()
                shutil.copy2(ROOT / "tools" / "__init__.py", asset / "tools" / "__init__.py")
                shutil.copytree(
                    ROOT / "tools" / name,
                    asset / "tools" / name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
                shutil.make_archive(str(build / name), "zip", asset)
                print(f"Built build/{name}.zip")


if __name__ == "__main__":
    main()
