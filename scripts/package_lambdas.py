"""Prepare Linux/Python 3.12 Lambda assets without AWS calls.

Most functions become ZIP files. The two that draw PDFs and images need system libraries, so
they share one container image: this writes its build folder, and CDK builds it on deploy.
"""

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
)
IMAGE_TOOL_NAMES = ("clean_figures", "generate_pdf")
IMAGE = "pdf-image"
API_FUNCTION_NAMES = ("documents", "invoke_runtime")
FUNCTION_NAMES = TOOL_NAMES + API_FUNCTION_NAMES + (IMAGE,)
NO_CACHE = shutil.ignore_patterns("__pycache__")


def export_requirements(target, *extras):
    command = ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes"]
    for extra in extras:
        command += ["--extra", extra]
    subprocess.run(
        [*command, "--output-file", str(target)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL
    )


def prepare_image(folder):
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    shutil.copy2(ROOT / "tools" / "generate_pdf" / "Dockerfile", folder)
    export_requirements(folder / "requirements.txt", "pdf")
    shutil.copytree(ROOT / "shared", folder / "shared", ignore=NO_CACHE)
    (folder / "tools").mkdir()
    shutil.copy2(ROOT / "tools" / "__init__.py", folder / "tools")
    for name in IMAGE_TOOL_NAMES:
        shutil.copytree(ROOT / "tools" / name, folder / "tools" / name, ignore=NO_CACHE)
    print(f"Prepared build/{IMAGE}/")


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
    if IMAGE in selected:
        prepare_image(build / IMAGE)
    names = [name for name in selected if name != IMAGE]
    if not names:
        return
    with tempfile.TemporaryDirectory(prefix="package-", dir=build) as temp:
        temporary = Path(temp)
        requirements, dependencies = temporary / "requirements.txt", temporary / "dependencies"
        export_requirements(requirements)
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
        for name in names:
            asset = temporary / name
            shutil.copytree(dependencies, asset)
            shutil.copytree(ROOT / "shared", asset / "shared", ignore=NO_CACHE)
            package = "functions" if name in API_FUNCTION_NAMES else "tools"
            (asset / package).mkdir()
            shutil.copy2(ROOT / package / "__init__.py", asset / package / "__init__.py")
            shutil.copytree(ROOT / package / name, asset / package / name, ignore=NO_CACHE)
            shutil.make_archive(str(build / name), "zip", asset)
            print(f"Built build/{name}.zip")


if __name__ == "__main__":
    main()
