"""Safely restore the raw-data archive into this project's data/raw directory."""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def restore_raw_data(archive_path: Path, project_root: Path = ROOT) -> dict[str, int | str]:
    archive_path = Path(archive_path).resolve()
    project_root = Path(project_root).resolve()
    destination_root = (project_root / "data" / "raw").resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"Raw-data archive not found: {archive_path}")
    restored = 0
    with zipfile.ZipFile(archive_path, "r") as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if not members:
            raise ValueError("The raw-data archive is empty")
        for member in members:
            name = member.filename.replace("\\", "/")
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or (path.parts and ":" in path.parts[0]):
                raise ValueError(f"Unsafe path in raw-data archive: {member.filename}")
            if len(path.parts) < 3 or path.parts[:2] != ("data", "raw"):
                raise ValueError(f"Unexpected file outside data/raw in archive: {member.filename}")
            target = destination_root.joinpath(*path.parts[2:]).resolve()
            if destination_root not in target.parents:
                raise ValueError(f"Archive path escapes data/raw: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            data = archive.read(member)
            temporary = target.with_suffix(target.suffix + ".restore-tmp")
            temporary.write_bytes(data)
            temporary.replace(target)
            restored += 1
    required = destination_root / "bl1_2010.json"
    if not required.is_file():
        raise ValueError("Archive did not restore the required data/raw/bl1_2010.json file")
    return {"archive": str(archive_path), "destination": str(destination_root), "files_restored": restored}


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore raw API responses safely below data/raw")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(restore_raw_data(args.archive))


if __name__ == "__main__":
    main()
