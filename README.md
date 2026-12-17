# Roblox Build Check

An offline preflight for Rojo projects. It reports missing local files and
stale generated assets before a build. It requires Python 3.11+ and no
third-party packages.

Rojo 7.7.1 can succeed while omitting a missing asset. For example,
`"Map": { "$className": "Folder", "$path": "generated/map.rbxm" }` can
produce an empty folder. Build Check reports the missing `$path` instead.

## Try it

From the repository root:

```sh
python roblox_build_check.py check examples/demo.project.json --manifest examples/banner.stamp.json
rojo build examples/demo.project.json -o examples/demo.rbxlx
```

Edit `examples/banner-source.txt` and rerun the check. It exits with code 1
and names the changed input. To regenerate the demo and update its stamp:

```sh
python examples/generate_banner.py
python roblox_build_check.py stamp examples/banner.stamp.json --output generated/banner.txt --input banner-source.txt --input generate_banner.py
```

## Use it in your project

- Pass a `.project.json` file to `check`. It follows explicit `$path`
  references, including nested project files. Paths resolve relative to
  the project that declares them. Missing `{"optional": "path"}` targets
  are allowed; required paths in an existing optional project still count.
- To check generated files, run your generator first, then `stamp` one
  output and its inputs. Paths passed to `stamp` are relative to the stamp
  file. Include the generator as an input if changes to its code should
  invalidate the stamp. Use one `--manifest` per stamp with `check`, or omit
  it to check paths only. Stamps use SHA-256 and cover only the named files;
  they do not prove the generator ran or infer dependencies.

Run `check` before `rojo build` in CI. The checker reads strict JSON
(including `.project.jsonc` files that contain strict JSON), rejects cyclic
project references, and does not discover projects inside directories,
apply custom sync rules, resolve Roblox asset IDs, or validate conversion.

| Exit code | Meaning |
| --- | --- |
| 0 | Check passed or stamp written |
| 1 | Missing or changed build file |
| 2 | Invalid arguments, data, or filesystem error |

`check` is read-only. `stamp` updates only the requested stamp and refuses
to overwrite an existing file that is not a valid stamp.

## Development

```sh
python -m unittest discover -s tests
```

References: [Rojo project format](https://rojo.space/docs/v7/project-format/)
and [Rojo 7.7.1 project loading](https://github.com/rojo-rbx/rojo/blob/v7.7.1/src/snapshot_middleware/project.rs).
This independent project was developed with assistance from OpenAI Codex.
Licensed under [MIT](LICENSE).
