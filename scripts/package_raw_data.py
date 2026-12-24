"""Create the separately distributable raw-data ZIP used by clean Git clones."""
from __future__ import annotations

import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def package_raw_data(raw_dir: Path, output: Path) -> dict[str, int | str]:
    raw_dir = Path(raw_dir).resolve()
    output = Path(output).resolve()
    if not raw_dir.is_dir():
        raise FileNotFoundError(f"Raw data directory does not exist: {raw_dir}")
    files = sorted(path for path in raw_dir.rglob("*") if path.is_file() and not path.name.endswith(".tmp"))
    if not any(path.name == "bl1_2010.json" for path in files):
        raise ValueError("Raw data directory does not contain the required historical season files")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output == raw_dir or raw_dir in output.parents:
        raise ValueError("Output ZIP must be outside data/raw")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(raw_dir)
            archive.write(path, Path("data") / "raw" / relative)
    return {"archive": str(output), "files": len(files), "bytes": output.stat().st_size}


def main() -> None:
    parser = argparse.ArgumentParser(description="Package every saved raw response for a clean clone")
    parser.add_argument("--output", type=Path, default=ROOT / "Bundesliga_Match_Intelligence_Raw_Data.zip")
    args = parser.parse_args()
    result = package_raw_data(ROOT / "data" / "raw", args.output)
    print(result)


if __name__ == "__main__":
    main()
