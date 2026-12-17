# Roblox Build Check

A small, offline preflight for Rojo projects. Finds missing filesystem targets
and detects generated files that no longer match their stamped inputs. It
never builds, publishes, or changes a place. Requires Python 3.11+ and no
third-party packages.

For example, Rojo 7.7.1 can build this node as an empty Folder if the
model is missing:

```json
"Map": { "$className": "Folder", "$path": "generated/map.rbxm" }
```

The preflight fails instead, pointing to `Map.$path`. If skipping a target
is deliberate, use Rojo's `{ "optional": "path" }` form.

## Quick start

From this repository:

```sh
python roblox_build_check.py check examples/demo.project.json --manifest examples/banner.stamp.json
rojo build examples/demo.project.json -o examples/demo.rbxlx
```

Try editing `examples/banner-source.txt` and repeat the check: it names the
changed input and exits with code 1. Rebuild the generated banner and stamp
it explicitly:

```sh
python examples/generate_banner.py
python roblox_build_check.py stamp examples/banner.stamp.json --output generated/banner.txt --input banner-source.txt --input generate_banner.py
python roblox_build_check.py check examples/demo.project.json --manifest examples/banner.stamp.json
```

Run the first command with your own Rojo project file. Use one
`--manifest` per generated output you want checked, or omit it if you only
need path checks. Paths passed to `stamp` are relative to the manifest
directory; use one `--input` per contributing file, including generator
code where relevant. Run the actual generator before stamping. The stamp
compares exact SHA-256 file contents, not modification dates. It cannot
prove that the output was generated correctly, infer dependencies, or
discover new unlisted inputs.

## Scope and exit codes

- Checks explicit `$path` entries, including existing project files named
  by a `$path`. Each project's paths resolve relative to that file. A
  missing `{ "optional": "path" }` reference is allowed; if it names an
  existing project file, that file's required targets are still checked.
  A missing required string is flagged even when Rojo can build without
  it. The checker rejects cycles and recursive aliases of an active file;
  shared project files mounted separately are checked in each path context.
- Reads strict JSON in both `.project.json` and `.project.jsonc` files;
  comments and trailing commas are not supported. It does not discover
  projects inside referenced directories, follow custom sync rules,
  interpret Roblox asset IDs, or validate how Rojo converts files. Keep
  `rojo build` in CI, after this preflight.
- Returns 0 on success, 1 for missing or changed build inputs/outputs, and
  2 for bad arguments, invalid project or manifest data, or I/O errors.
  `check` never writes. `stamp` only replaces the requested manifest
  after successfully hashing its files; it refuses to overwrite a file
  that is not already a valid stamp.

Rojo references: [Project format](https://rojo.space/docs/v7/project-format/)
and [project snapshot implementation (7.7.1)](https://github.com/rojo-rbx/rojo/blob/v7.7.1/src/snapshot_middleware/project.rs).

```sh
python -m unittest discover -s tests
```
