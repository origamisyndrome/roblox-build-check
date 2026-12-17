"""Check explicit Rojo filesystem targets and optionally stamp generated files."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


PROJECT_SUFFIXES = (".project.json", ".project.jsonc")
NODE_FIELDS = {
    "$attributes", "$className", "$id", "$ignoreUnknownInstances",
    "$path", "$properties",
}


def json_object(path):
    def invalid_constant(token):
        raise ValueError(f"invalid JSON constant {token}")

    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid_constant)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path}: invalid JSON: {error}") from error


def project_targets(project):
    if not project.name.endswith(PROJECT_SUFFIXES):
        raise ValueError(f"{project}: expected a .project.json or .project.jsonc file")
    data = json_object(project)
    if not isinstance(data, dict) or "tree" not in data:
        raise ValueError(f"{project}: expected a project object with a tree")

    pending = [("tree", data["tree"])]
    while pending:
        location, node = pending.pop()
        if not isinstance(node, dict):
            raise ValueError(f"{project}: {location}: expected an instance object")
        spec = node.get("$path")
        if spec is not None:
            optional = isinstance(spec, dict)
            raw = spec.get("optional") if optional else spec
            setting = f"{project}: {location}.$path"
            if not isinstance(raw, str):
                raise ValueError(f'{setting}: expected a path string or {{"optional": "path"}}')
            yield setting, raw, optional

        pending.extend(
            (f"{location}[{name!r}]", child)
            for name, child in reversed(node.items())
            if name not in NODE_FIELDS
        )


def missing_targets(project):
    def key(path):
        # Windows resolves .. lexically before following a directory junction.
        try:
            base = Path(os.path.abspath(path.parent)) if os.name == "nt" else path.parent.resolve()
            return path.resolve(), base
        except RuntimeError as error:  # Path.resolve can raise this for loops before 3.13.
            raise ValueError(f"{path}: {error}") from error

    first, base = key(project)
    active = {first: (base, project, project_targets(project))}
    finished = set()
    while active:
        current = next(reversed(active))
        base, source, targets = active[current]
        for setting, raw, optional in targets:
            try:
                target = source.parent / raw
                mode = target.stat().st_mode
            except (FileNotFoundError, NotADirectoryError):
                if not optional:
                    yield f"{setting}: missing target {raw!r}"
                continue
            except (OSError, ValueError) as error:
                raise ValueError(f"{setting} ({raw!r}): {error}") from error

            if stat.S_ISREG(mode) and target.name.endswith(PROJECT_SUFFIXES):
                child, child_base = key(target)
                if child in active:
                    reason = "project reference cycle" if child_base == active[child][0] else "recursive project alias"
                    trail = " -> ".join(str(source) for _, source, _ in active.values())
                    raise ValueError(f"{setting}: {reason}: {trail} -> {target}")
                if (child, child_base) not in finished:
                    active[child] = (child_base, target, project_targets(target))
                    break
        else:
            del active[current]
            finished.add((current, base))


def file_hash(path):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"{path}: expected a regular file")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def stamp(manifest, output, inputs):
    base = manifest.parent
    files = [output, *inputs]
    if any(path.anchor for path in files):
        raise ValueError("stamp inputs and output must be relative to the manifest directory")
    paths = [base / path for path in files]
    identities = {path.resolve() for path in paths}
    if len(identities) != len(paths) or manifest.resolve() in identities:
        raise ValueError("stamp requires distinct manifest, output, and input files")

    names = [path.as_posix() for path in files]
    document = {
        "version": 1,
        "output": names[0],
        "sha256": {name: file_hash(path) for name, path in zip(names, paths)},
    }
    try:
        read_stamp(manifest)
    except FileNotFoundError:
        pass
    except ValueError as error:
        raise ValueError(f"refusing to overwrite an invalid stamp: {error}") from error

    text = json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    with NamedTemporaryFile(
        dir=base, mode="w", encoding="utf-8", newline="\n", delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(text)
            file.close()
            temporary.replace(manifest)
        finally:
            temporary.unlink(missing_ok=True)


def read_stamp(manifest):
    data = json_object(manifest)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError(f"{manifest}: expected a version 1 stamp")
    hashes = data.get("sha256")
    output = data.get("output")
    if not (
        isinstance(hashes, dict) and len(hashes) >= 2
        and isinstance(output, str) and output in hashes
        and all(
            name and not Path(name).anchor and isinstance(digest, str)
            and re.fullmatch(r"[0-9a-f]{64}", digest)
            for name, digest in hashes.items()
        )
    ):
        raise ValueError(f"{manifest}: invalid output or file hashes")
    return output, hashes


def manifest_issues(manifest):
    try:
        output, hashes = read_stamp(manifest)
    except (FileNotFoundError, NotADirectoryError):
        yield f"{manifest}: missing stamp; regenerate the output and stamp it"
        return

    for name, expected in hashes.items():
        role = "output" if name == output else "input"
        try:
            actual = file_hash(manifest.parent / name)
        except (FileNotFoundError, NotADirectoryError):
            yield f"{manifest}: missing {role} {name!r}"
        else:
            if actual != expected:
                yield f"{manifest}: {role} {name!r} changed since stamp"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check Rojo targets and optional stamps")
    check.add_argument("project", type=Path)
    check.add_argument("--manifest", action="append", type=Path, default=[])
    record = commands.add_parser("stamp", help="record generated output and input hashes")
    record.add_argument("manifest", type=Path)
    record.add_argument("--output", required=True, type=Path, help="relative to the stamp directory")
    record.add_argument(
        "--input", required=True, action="append", type=Path, help="relative to the stamp directory"
    )
    args = parser.parse_args()

    try:
        if args.command == "stamp":
            stamp(args.manifest, args.output, args.input)
            print(f"Stamped {args.manifest}")
        else:
            issues = list(missing_targets(args.project))
            for manifest in args.manifest:
                issues.extend(manifest_issues(manifest))
            if issues:
                print("\n".join(issues), file=sys.stderr)
                return 1
            print(f"OK: {args.project}")
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
