import json
from copy import deepcopy

import pytest
from draftsman.utils import JSON_to_string

from factorio_blueprint_linter.blueprints import load_document
from factorio_blueprint_linter.cli import main

VERSION = (2 << 48) | (77 << 16)


def entity(number, name, **behavior):
    result = {
        "entity_number": number,
        "name": name,
        "position": {"x": number * 3 + 0.5, "y": 0.5},
    }
    if behavior:
        result["control_behavior"] = behavior
    return result


def single_blueprint(entities, wires):
    return {
        "blueprint": {
            "item": "blueprint",
            "version": VERSION,
            "entities": entities,
            "wires": wires,
        },
    }


def save_blueprint(path, document):
    path.write_text(JSON_to_string(document), encoding="ascii")
    return str(path)


@pytest.mark.parametrize(
    "name, flags",
    [
        ("assembling-machine-2", {"set_recipe": True, "read_ingredients": True}),
        (
            "asteroid-collector",
            {"circuit_set_filters": True, "circuit_read_contents": True},
        ),
    ],
)
def test_split_round_trip_preserves_nested_blueprint(tmp_path, capsys, name, flags):
    machine = entity(1, name, **flags)
    machine["tags"] = {"mod-value": "迁移"}
    leaf = single_blueprint(
        [machine, entity(2, "small-electric-pole")],
        [[1, 1, 2, 1], [1, 2, 2, 2]],
    )
    book = {
        "blueprint_book": {
            "item": "blueprint-book",
            "version": VERSION,
            "active_index": 3,
            "blueprints": [
                {
                    "index": 1,
                    "upgrade_planner": {"item": "upgrade-planner", "version": VERSION},
                },
                {
                    "index": 3,
                    "blueprint_book": {
                        "version": VERSION,
                        "blueprints": [
                            {"index": 7, **leaf},
                        ],
                    },
                },
            ],
        },
    }
    source = save_blueprint(tmp_path / "original.txt", book)
    output = tmp_path / "fixed.txt"

    assert main(["lint", source, "--json"]) == 1
    findings = json.loads(capsys.readouterr().out)
    assert [(finding["rule"], finding["entity"]) for finding in findings] == [
        ("FBL001", "3/7:1")
    ]

    command = ["split", source, "--entity", "3/7:1", "--input", "green"]
    assert main(command) == 0
    assert "Preview" in capsys.readouterr().out
    assert not output.exists()
    assert main([*command, "--output", str(output)]) == 0
    assert "Applied" in capsys.readouterr().out

    expected = deepcopy(book)
    expected_machine = expected["blueprint_book"]["blueprints"][1]["blueprint_book"][
        "blueprints"
    ][0]["blueprint"]["entities"][0]
    expected_machine["control_behavior"].update(
        input_networks={"red": False, "green": True},
        output_networks={"red": True, "green": False},
    )
    assert load_document(output.read_text()) == expected
    assert load_document((tmp_path / "original.txt").read_text()) == book
    assert main(["lint", str(output)]) == 0
    assert main(["split", str(output), "--entity", "3/7:1", "--input", "green"]) == 0
    assert "already use" in capsys.readouterr().out

    assert main([*command, "--output", str(output)]) == 2
    assert load_document(output.read_text()) == expected


def test_shared_network_keeps_combinator_ports_separate(tmp_path, capsys):
    document = single_blueprint(
        [
            entity(1, "assembling-machine-2", set_recipe=True),
            entity(2, "foundry", read_contents=True),
            entity(3, "arithmetic-combinator"),
            entity(4, "small-electric-pole"),
        ],
        [[1, 1, 4, 1], [4, 1, 3, 1], [3, 3, 2, 1]],
    )
    path = tmp_path / "network.txt"
    assert main(["lint", save_blueprint(path, document)]) == 0
    capsys.readouterr()

    document["blueprint"]["wires"].append([3, 1, 3, 3])
    assert main(["lint", save_blueprint(path, document)]) == 1
    assert "FBL002 root:1" in capsys.readouterr().out


def test_split_rejects_dropping_enable_condition_source(tmp_path, capsys):
    behavior = {
        "set_recipe": True,
        "read_contents": True,
        "circuit_enabled": True,
        "circuit_condition": {
            "first_signal": {"type": "virtual", "name": "signal-A"},
            "comparator": ">",
            "constant": 0,
        },
    }
    document = single_blueprint(
        [
            entity(1, "assembling-machine-2", **behavior),
            entity(2, "small-electric-pole"),
            entity(
                3,
                "constant-combinator",
                sections={
                    "sections": [
                        {
                            "filters": [
                                {
                                    "type": "virtual",
                                    "name": "signal-A",
                                    "count": 100,
                                    "index": 1,
                                },
                            ]
                        }
                    ]
                },
            ),
        ],
        [[1, 1, 2, 1], [1, 2, 2, 2], [2, 1, 3, 1]],
    )
    path = tmp_path / "condition.txt"
    source = save_blueprint(path, document)
    output = tmp_path / "fixed.txt"
    assert (
        main(
            [
                "split",
                source,
                "--entity",
                "1",
                "--input",
                "green",
                "--output",
                str(output),
            ]
        )
        == 2
    )
    assert "signal-A on red" in capsys.readouterr().err
    assert not output.exists()
    assert main(["split", source, "--entity", "1", "--input", "red"]) == 0
    capsys.readouterr()

    document["blueprint"]["entities"][0]["control_behavior"]["input_networks"] = {
        "red": False
    }
    assert main(["lint", save_blueprint(path, document)]) == 1
    assert "FBL003 root:1" in capsys.readouterr().out


def test_split_requires_both_wires(tmp_path, capsys):
    document = single_blueprint(
        [
            entity(1, "assembling-machine-2", set_recipe=True, read_contents=True),
            entity(2, "small-electric-pole"),
        ],
        [[1, 1, 2, 1]],
    )
    source = save_blueprint(tmp_path / "one-color.txt", document)
    assert main(["split", source, "--entity", "1", "--input", "green"]) == 2
    assert (
        "red and green circuit wires must already be connected"
        in capsys.readouterr().err
    )


def test_invalid_exchange_string(tmp_path, capsys):
    source = tmp_path / "bad.txt"
    source.write_text("0invalid")
    assert main(["lint", str(source)]) == 2
    assert "Could not decode" in capsys.readouterr().err
