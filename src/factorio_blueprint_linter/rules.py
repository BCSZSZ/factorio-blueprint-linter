from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .blueprints import JsonObject
from .circuits import COLOR_CONNECTORS, Circuits, signal_id

ASSEMBLERS = {
    "assembling-machine-1",
    "assembling-machine-2",
    "assembling-machine-3",
    "biochamber",
    "centrifuge",
    "chemical-plant",
    "crusher",
    "cryogenic-plant",
    "electromagnetic-plant",
    "foundry",
    "oil-refinery",
}
COLORS = set(COLOR_CONNECTORS)


@dataclass(frozen=True)
class Finding:
    rule: str
    entity: str
    name: str
    message: str


def selected_colors(behavior: JsonObject, field: str) -> set[str]:
    selection = behavior.get(field, {})
    if not isinstance(selection, dict) or any(
        type(selection.get(color, True)) is not bool for color in COLORS
    ):
        raise ValueError(f"Invalid {field} selection.")
    return {color for color in COLORS if selection.get(color, True)}


def read_flags(entity: JsonObject) -> list[str]:
    name = entity.get("name")
    behavior = entity.get("control_behavior", {})
    if name in ASSEMBLERS:
        fields = ("read_contents", "read_ingredients")
    elif name == "asteroid-collector":
        fields = ("circuit_read_contents",)
    else:
        return []
    return [field for field in fields if behavior.get(field) is True]


def setting_flag(entity: JsonObject) -> str | None:
    name = entity.get("name")
    if name in ASSEMBLERS:
        field = "set_recipe"
    elif name == "asteroid-collector":
        field = "circuit_set_filters"
    else:
        return None
    return field if entity.get("control_behavior", {}).get(field) is True else None


def excluded_condition_sources(
    circuit: Circuits, number: int, colors: set[str]
) -> Iterator[tuple[str, str]]:
    behavior = circuit.entities[number].get("control_behavior", {})
    if behavior.get("circuit_enabled") is not True:
        return
    condition = behavior.get("circuit_condition", {})
    signals = {
        signal
        for field in ("first_signal", "second_signal")
        if (signal := signal_id(condition.get(field))) is not None
    }
    for color, network in circuit.connections(number).items():
        if color in colors:
            for signal in sorted(signals & circuit.constants.get(network, set())):
                yield signal[1], color


def lint(circuit: Circuits) -> Iterator[Finding]:
    recipe_sources: dict[int, set[int]] = defaultdict(set)
    for number, entity in circuit.entities.items():
        if entity.get("name") in ASSEMBLERS and read_flags(entity):
            outputs = selected_colors(
                entity.get("control_behavior", {}), "output_networks"
            )
            for color, network in circuit.connections(number).items():
                if color in outputs:
                    recipe_sources[network].add(number)

    for number, entity in sorted(circuit.entities.items()):
        setter = setting_flag(entity)
        if setter is None:
            continue
        name = entity["name"]
        ref = f"{circuit.blueprint.path}:{number}"
        behavior = entity["control_behavior"]
        inputs = selected_colors(behavior, "input_networks")
        outputs = selected_colors(behavior, "output_networks")
        connections = circuit.connections(number)
        overlap = inputs & outputs & connections.keys()
        readers = read_flags(entity)
        if readers and overlap:
            colors = ", ".join(sorted(overlap))
            yield Finding(
                "FBL001",
                ref,
                name,
                f"{setter} and {' + '.join(readers)} share {colors} circuit I/O in 2.1.",
            )
        if setter == "set_recipe":
            for color, network in connections.items():
                producers = recipe_sources.get(network, set())
                count = len(producers) - (number in producers)
                if color in inputs and count:
                    yield Finding(
                        "FBL002",
                        ref,
                        name,
                        f"{color} recipe input shares a network with {count} other crafting "
                        "machine(s) broadcasting contents or ingredients.",
                    )
        for signal, color in excluded_condition_sources(
            circuit, number, COLORS - inputs
        ):
            yield Finding(
                "FBL003",
                ref,
                name,
                f"Enable condition uses {signal}, with a configured constant source on "
                f"excluded {color} input.",
            )


def plan_split(
    circuits: dict[str, Circuits], targets: list[str], input_color: str
) -> list[tuple[str, JsonObject]]:
    output_color = "red" if input_color == "green" else "green"
    changes = []
    for target in dict.fromkeys(targets):
        path, _, number_text = target.rpartition(":")
        path = path or "root"
        number = (
            int(number_text) if number_text.isascii() and number_text.isdecimal() else 0
        )
        ref = f"{path}:{number}"
        circuit = circuits.get(path)
        if circuit is None or number not in circuit.entities:
            raise ValueError(
                f"Unknown entity {target!r}. Use a number or a book path such as 2/0:42."
            )
        entity = circuit.entities[number]
        if not setting_flag(entity) or not read_flags(entity):
            raise ValueError(
                f"{ref}: expected a supported machine with both setting and reading enabled."
            )
        if circuit.connections(number).keys() != COLORS:
            raise ValueError(
                f"{ref}: red and green circuit wires must already be connected."
            )
        behavior = entity["control_behavior"]
        inputs = selected_colors(behavior, "input_networks")
        outputs = selected_colors(behavior, "output_networks")
        if inputs == {input_color} and outputs == {output_color}:
            continue
        if input_color not in inputs or output_color not in outputs:
            raise ValueError(
                f"{ref}: splitting would enable a previously disabled circuit color."
            )
        lost = list(excluded_condition_sources(circuit, number, inputs - {input_color}))
        if lost:
            sources = ", ".join(f"{signal} on {color}" for signal, color in lost)
            raise ValueError(
                f"{ref}: splitting would drop enable-condition constant sources: {sources}."
            )
        changes.append((ref, behavior))
    return changes
