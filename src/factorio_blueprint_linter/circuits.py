from collections import defaultdict
from collections.abc import Iterator

import networkx as nx

from .blueprints import Blueprint, JsonObject

# 1/2 are the regular or combinator input connectors, 3/4 are combinator outputs.
CONNECTOR_COLORS = {1: "red", 2: "green", 3: "red", 4: "green"}
COLOR_CONNECTORS = {"red": 1, "green": 2}
Endpoint = tuple[int, int]
Signal = tuple[str, str, str]


def signal_id(signal: object) -> Signal | None:
    if not isinstance(signal, dict) or not isinstance(signal.get("name"), str):
        return None
    return signal.get("type", "item"), signal["name"], signal.get("quality", "normal")


def constant_signals(behavior: JsonObject) -> Iterator[Signal]:
    if behavior.get("is_on") is False:
        return
    for section in behavior.get("sections", {}).get("sections", []):
        if section.get("active") is False or section.get("multiplier", 1) == 0:
            continue
        for slot in section.get("filters", []):
            signal = signal_id(slot)
            if signal is not None and slot.get("count", 0) != 0:
                yield signal


class Circuits:
    def __init__(self, blueprint: Blueprint):
        self.blueprint = blueprint
        self.entities: dict[int, JsonObject] = {}
        entries = blueprint.data.get("entities", [])
        if not isinstance(entries, list):
            raise ValueError(f"{blueprint.path}: expected a list of entities.")
        for entity in entries:
            number = entity.get("entity_number") if isinstance(entity, dict) else None
            if type(number) is not int or number < 1 or number in self.entities:
                raise ValueError(
                    f"{blueprint.path}: expected a unique positive entity number."
                )
            self.entities[number] = entity

        graph = nx.Graph()
        wires = blueprint.data.get("wires", [])
        if not isinstance(wires, list):
            raise ValueError(f"{blueprint.path}: expected a list of wires.")
        for wire in wires:
            if (
                not isinstance(wire, list)
                or len(wire) != 4
                or any(type(value) is not int for value in wire)
            ):
                raise ValueError(
                    f"{blueprint.path}: expected a four-integer wire connection."
                )
            start, start_connector, end, end_connector = wire
            color = CONNECTOR_COLORS.get(start_connector)
            if color is None and end_connector not in CONNECTOR_COLORS:
                continue  # Copper and other non-circuit connectors.
            if (
                color != CONNECTOR_COLORS.get(end_connector)
                or not {start, end} <= self.entities.keys()
            ):
                raise ValueError(f"{blueprint.path}: invalid circuit wire {wire}.")
            graph.add_edge((start, start_connector), (end, end_connector))

        self.networks: dict[Endpoint, int] = {
            endpoint: index
            for index, component in enumerate(nx.connected_components(graph))
            for endpoint in component
        }
        self.constants: dict[int, set[Signal]] = defaultdict(set)
        for number, entity in self.entities.items():
            if entity.get("name") != "constant-combinator":
                continue
            signals = set(constant_signals(entity.get("control_behavior", {})))
            for network in self.connections(number).values():
                self.constants[network].update(signals)

    def connections(self, number: int) -> dict[str, int]:
        return {
            color: self.networks[number, connector]
            for color, connector in COLOR_CONNECTORS.items()
            if (number, connector) in self.networks
        }
