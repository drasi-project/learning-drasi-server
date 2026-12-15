#!/usr/bin/env python3
# Copyright 2026 The Drasi Authors.
# Licensed under the Apache License, Version 2.0.
"""Print the components and connections of a running Drasi Server instance.

Tutorial helpers pass the `data` of `GET /api/v1/instances/<instance>/definition`
(what each component reads) and of `GET /api/v1/instances/<instance>/runtime`
(each component's status) to render(). Components the Server adds and owns
itself, such as its live-view reaction, are counted but not listed.
"""

import re

SECTIONS = (
    ("bootstrapProviders", "bootstrap provider"),
    ("sources", "source"),
    ("continuousModels", "continuous model"),
    ("reactions", "reaction"),
    ("services", "service"),
)
ROLE_ORDER = ("bootstrap provider", "source", "continuous model", "continuous query", "reaction",
              "service")


def _producer(entry, names):
    """The producer an `inputs` entry reads: `name`, `name.port` or `{from: name}`."""
    if isinstance(entry, dict):
        return entry["from"]
    if entry in names:
        return entry
    return entry.rsplit(".", 1)[0] if "." in entry else entry


def _words(role):
    """A runtime role in words: `continuousModel` is `continuous model`."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", role).lower()


def summarize(definition, runtime):
    """Return ({name: (role, status)}, {(producer, subscriber): kinds})."""
    statuses = {item["name"]: item for item in runtime.get("components", [])}
    components = {}
    for section, role in SECTIONS:
        for name in definition.get(section) or {}:
            observed = statuses.get(name, {})
            display_role = _words(observed.get("role", role))
            if display_role == "continuous model" and observed.get("continuousQuery") is True:
                display_role = "continuous query"
            components[name] = (display_role, observed.get("status", "-"))
    edges = {}
    for section, _ in SECTIONS:
        for name, entry in (definition.get(section) or {}).items():
            for item in entry.get("inputs") or []:
                producer = _producer(item, components)
                edges.setdefault((producer, name), set()).add("data")
            bootstrap = entry.get("bootstrap")
            if isinstance(bootstrap, dict) and bootstrap.get("provider"):
                edges.setdefault((bootstrap["provider"], name), set()).add("bootstrap")
    return components, edges


def _depths(names, edges):
    """Longest distance from a component without inputs, so chains read in order."""
    depth = dict.fromkeys(names, 0)
    for _ in range(len(names)):
        changed = False
        for source, target in edges:
            if source in depth and target in depth and depth[target] < depth[source] + 1:
                depth[target] = depth[source] + 1
                changed = True
        if not changed:
            break
    return depth


def render(definition, runtime, instance=None):
    components, edges = summarize(definition, runtime)
    depth = _depths(components, edges)

    def order(name):
        role = components[name][0]
        rank = ROLE_ORDER.index(role) if role in ROLE_ORDER else len(ROLE_ORDER)
        return depth[name], rank, name

    ordered = sorted(components, key=order)
    width = max((len(name) for name in ordered), default=0)
    role_width = max([9] + [len(components[name][0]) for name in ordered])
    title = f"Graph {instance}" if instance else "Graph"
    if "revision" in runtime:
        title += f" (revision {runtime['revision']})"
    lines = [title, "", "Components:"]
    for name in ordered:
        role, status = components[name]
        lines.append(f"  {name.ljust(width)}  {role.ljust(role_width)}  {status}")
    owned = [item for item in runtime.get("components", []) if item.get("owner")]
    if owned:
        lines.append(f"  ({len(owned)} Server-owned component(s) hidden)")
    lines += ["", "Connections:"]
    rank = {name: position for position, name in enumerate(ordered)}
    for (source, target), kinds in sorted(
            edges.items(), key=lambda item: (rank.get(item[0][0], -1), rank.get(item[0][1], -1))):
        label = "" if kinds == {"data"} else f"  ({' + '.join(sorted(kinds))})"
        lines.append(f"  {source} -> {target}{label}")
    if not edges:
        lines.append("  (none)")
    return "\n".join(lines)
