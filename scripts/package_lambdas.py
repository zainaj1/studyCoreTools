"""Build Linux/Python 3.12 ZIP assets using wheels, without Docker or AWS calls."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL_NAMES = (
    "list_inputs",
    "read_notes",
    "read_slide",
    "read_artifact",
    "save_artifact",
    "clean_figures",
    "generate_pdf",
)
API_FUNCTION_NAMES = ("documents", "invoke_runtime")
FUNCTION_NAMES = TOOL_NAMES + API_FUNCTION_NAMES
PDF_FUNCTION_NAMES = ("clean_figures", "generate_pdf")  # Need the larger dependency set.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--function",
        "--tool",
        dest="function",
        choices=FUNCTION_NAMES,
        help="Build only this Lambda",
    )
    args = parser.parse_args()
    selected = (args.function,) if args.function else FUNCTION_NAMES
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="package-", dir=build) as temp:
        temporary = Path(temp)
        for extra in ("base", "pdf"):
            group = [name for name in selected if (name in PDF_FUNCTION_NAMES) == (extra == "pdf")]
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
                package = "functions" if name in API_FUNCTION_NAMES else "tools"
                (asset / package).mkdir()
                shutil.copy2(ROOT / package / "__init__.py", asset / package / "__init__.py")
                shutil.copytree(
                    ROOT / package / name,
                    asset / package / name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
                shutil.make_archive(str(build / name), "zip", asset)
                print(f"Built build/{name}.zip")


if __name__ == "__main__":
    main()
