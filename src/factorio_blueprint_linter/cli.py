import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from draftsman.utils import JSON_to_string

from .blueprints import load_document, walk_blueprints
from .circuits import COLOR_CONNECTORS, Circuits
from .rules import lint, plan_split


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fbl", description="Check Factorio 2.0 to 2.1 circuit migration risks."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser(
        "lint", help="report circuit risks in a blueprint or book"
    )
    report.add_argument(
        "blueprint", help="blueprint text file, or - for standard input"
    )
    report.add_argument("--json", action="store_true", help="write findings as JSON")
    split = commands.add_parser(
        "split", help="preview or apply a red/green split for Factorio 2.1"
    )
    split.add_argument("blueprint", help="blueprint text file, or - for standard input")
    split.add_argument(
        "--entity",
        action="append",
        required=True,
        help="entity number or book path:number, repeatable",
    )
    split.add_argument(
        "--input",
        choices=COLOR_CONNECTORS,
        required=True,
        help="input color, with output on the other color",
    )
    split.add_argument(
        "--output", type=Path, help="write an import string to a new file"
    )
    args = parser.parse_args(argv)

    try:
        raw = (
            sys.stdin.read()
            if args.blueprint == "-"
            else Path(args.blueprint).read_text(encoding="utf-8")
        )
        document = load_document(raw)
        circuits = {
            blueprint.path: Circuits(blueprint)
            for blueprint in walk_blueprints(document)
        }
        if args.command == "lint":
            findings = [
                finding for circuit in circuits.values() for finding in lint(circuit)
            ]
            if args.json:
                print(json.dumps([asdict(finding) for finding in findings], indent=2))
            elif findings:
                for finding in findings:
                    print(
                        f"{finding.rule} {finding.entity} {finding.name}: {finding.message}"
                    )
            else:
                print("No circuit findings.")
            return int(bool(findings))

        changes = plan_split(circuits, args.entity, args.input)
        output_color = "red" if args.input == "green" else "green"
        if args.output is not None:
            for _, behavior in changes:
                behavior["input_networks"] = {
                    color: color == args.input for color in COLOR_CONNECTORS
                }
                behavior["output_networks"] = {
                    color: color == output_color for color in COLOR_CONNECTORS
                }
            encoded = JSON_to_string(document)
            with args.output.open("x", encoding="ascii") as handle:
                handle.write(encoded + "\n")
        mode = "Applied" if args.output is not None else "Preview"
        for ref, _ in changes:
            print(f"{mode} {ref}: input {args.input}, output {output_color}.")
        if not changes:
            print("Selected entities already use the requested split.")
        return 0
    except (OSError, ValueError) as exc:
        print(f"fbl: {exc}", file=sys.stderr)
        return 2
