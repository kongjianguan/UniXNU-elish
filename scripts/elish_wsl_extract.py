import argparse
from pathlib import Path, PurePosixPath, PureWindowsPath
import sys
import tarfile


def verify_members(members, root, expected):
    paths = {}
    if not members:
        raise ValueError("archive has no entries")
    for member in members:
        path = PurePosixPath(member.name)
        if (
            path.is_absolute() or PureWindowsPath(member.name).drive or "\\" in member.name
            or not path.parts or ".." in path.parts
            or path.parts[0] != expected or path in paths
        ):
            raise ValueError(f"invalid archive path: {member.name!r}")
        if not (member.isdir() or member.isreg()):
            raise ValueError(f"unsupported archive entry: {member.name!r}")
        paths[path] = member.isdir()

    for path, directory in paths.items():
        for parent in path.parents:
            if parent in paths and not paths[parent]:
                raise ValueError(f"archive parent is a regular file: {parent}")
        for parent in reversed(path.parents):
            target = root / parent
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                raise ValueError(f"unsafe extraction directory: {target}")
        target = root / path
        if target.is_symlink() or (
            target.exists() and (
                (directory and not target.is_dir())
                or (not directory and (not target.is_file() or target.stat().st_nlink != 1))
            )
        ):
            raise ValueError(f"unsafe extraction destination: {target}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("expected")
    args = parser.parse_args()
    try:
        with tarfile.open(args.archive, "r:gz") as archive:
            members = archive.getmembers()
            dest = args.destination.resolve()
            verify_members(members, dest, args.expected)
            dest.mkdir(parents=True, exist_ok=True)
            archive.extractall(path=dest, members=members, filter="data")
    except (OSError, ValueError, tarfile.TarError) as error:
        print(f"FAIL: wsl-pull archive rejected: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
