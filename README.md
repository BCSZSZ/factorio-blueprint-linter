# Factorio Blueprint Linter

A Python CLI that checks Factorio 2.0 and 2.1 blueprints for circuit migration risks. Factorio 2.1 removed automatic self-subtraction on several circuit-controlled machines. A machine that writes to the wire it reads can now feed its own signals into recipe or filter selection. [Factorio Friday Facts #443](https://www.factorio.com/blog/post/fff-443)

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and save the exported blueprint or blueprint book string to a text file. The CLI also accepts decoded blueprint JSON and reads standard input when the file argument is `-`.

```sh
uv sync
uv run fbl lint blueprint.txt
uv run fbl lint blueprint.txt --json
```

| Rule | Finding |
| --- | --- |
| FBL001 | A crafting machine sets its recipe while broadcasting contents or ingredients on the same wire, or an asteroid collector sets filters while broadcasting contents on the same wire. |
| FBL002 | A crafting machine's recipe input shares a wire network with another crafting machine broadcasting contents or ingredients. |
| FBL003 | A signal in an enabled circuit condition has a configured constant-combinator source on an excluded input wire. |

Findings include the entity number and its blueprint book path. `root:42` refers to a standalone blueprint. `2/0:42` refers to entity 42 in slot 0 of the nested book in slot 2, using the stored zero-based indices. The lint command exits with 0 for no findings, 1 for findings, and 2 for invalid input.

## Split circuit input and output

Choose the intended input wire color. Output uses the other color. Repeat `--entity` to patch several machines in the same export. The first command previews the split and the second writes a new import string for Factorio 2.1.

```sh
uv run fbl split blueprint.txt --entity 42 --input green
uv run fbl split blueprint.txt --entity 42 --input green --output blueprint-2.1.txt
uv run fbl lint blueprint-2.1.txt
```

Both wire colors must already be connected to each selected entity. The split stops if it would enable a previously disabled wire color or disconnect a detectable constant-combinator source named in an enable condition. The export changes only the selected machines' input and output network settings and retains the source blueprint version. Factorio 2.1.25 accepted those settings on an export stamped 2.0 in a headless import test. [Factorio circuit network settings](https://lua-api.factorio.com/latest/concepts/CircuitNetworkSelection.html)

The rules model the physical red and green wires inside each blueprint. Runtime signal values, wireless links, external wires, combinator timing, and machines added by mods are outside this version's analysis. Verify the recipe signals and downstream behavior in-game after choosing a split.

## Development

```sh
uv sync --locked
uv run pytest
```

Draftsman handles exchange-string decoding and encoding, and NetworkX indexes the connected circuit networks. [Draftsman codec](https://factorio-draftsman.readthedocs.io/en/latest/reference/utils.html#encoding-decoding-operations) · [Factorio wire tuples](https://lua-api.factorio.com/latest/concepts/BlueprintWire.html)
