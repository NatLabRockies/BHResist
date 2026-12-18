"""Stage the local Pyodide runtime and locked pure-Python code for Angular."""

from importlib.metadata import distribution
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

WEB = Path(__file__).resolve().parents[1]
ROOT = WEB.parent
DEST = WEB / "public" / "runtime"


def bundle() -> None:
    """Keep generated assets out of source control."""
    DEST.mkdir(exist_ok=True)
    for name in ("pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json", "python_stdlib.zip"):
        copyfile(WEB / "node_modules" / "pyodide" / name, DEST / name)

    with ZipFile(DEST / "bhresist.zip", "w", compression=ZIP_DEFLATED) as archive:
        for path in (ROOT / "bhr").glob("*.py"):
            archive.write(path, path.relative_to(ROOT))
        archive.write(ROOT / "LICENSE", "BHResist-LICENSE")
        archive.write(WEB / "scripts" / "calculator.py", "calculator.py")
        for package in ("SecondaryCoolantProps", "click"):
            for file in distribution(package).files or ():
                if ".." not in file.parts and file.suffix != ".pyc":
                    archive.write(file.locate(), str(file))


if __name__ == "__main__":
    bundle()
