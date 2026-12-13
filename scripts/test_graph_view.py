# Copyright 2026 The Drasi Authors.
# Licensed under the Apache License, Version 2.0.

import unittest

import graph_view


# GET .../definition and GET .../runtime for Source -> Query -> Query -> Reaction.
DEFINITION = {
    "version": 1,
    "sources": {"my-postgres": {"kind": "drasi.postgres/changes",
                                "bootstrap": {"provider": "my-postgres-bootstrap"}}},
    "bootstrapProviders": {"my-postgres-bootstrap": {"kind": "drasi.postgres/coordinated-changes-bootstrap"}},
    "continuousModels": {
        "message-counts": {"kind": "drasi.query/indexed", "inputs": ["all-messages"]},
        "all-messages": {"kind": "drasi.query/indexed", "inputs": [{"from": "my-postgres"}]},
    },
    "reactions": {"log-reaction": {"kind": "drasi.standard/log",
                                   "inputs": ["all-messages", "message-counts.out"]}},
}


def runtime(*components):
    return {"instanceId": "getting-started-server", "revision": 7, "components": [
        {"name": name, "id": name, "role": role, "status": status, **extra}
        for name, role, status, extra in components]}


RUNTIME = runtime(
    ("my-postgres", "source", "Running", {}),
    ("all-messages", "continuousQuery", "Running", {}),
    ("message-counts", "continuousQuery", "Error", {}),
    ("log-reaction", "reaction", "Running", {}),
    ("drasi-server.live-view", "reaction", "Running", {"owner": "drasi-server"}),
)


class GraphViewTests(unittest.TestCase):
    def test_connections_follow_inputs_and_bootstrap_providers(self):
        components, edges = graph_view.summarize(DEFINITION, RUNTIME)
        self.assertEqual(components["all-messages"], ("continuous query", "Running"))
        self.assertEqual(components["my-postgres-bootstrap"], ("bootstrap provider", "-"))
        self.assertNotIn("drasi-server.live-view", components)
        self.assertEqual(edges, {
            ("my-postgres-bootstrap", "my-postgres"): {"bootstrap"},
            ("my-postgres", "all-messages"): {"data"},
            ("all-messages", "message-counts"): {"data"},
            ("all-messages", "log-reaction"): {"data"},
            ("message-counts", "log-reaction"): {"data"},
        })

    def test_render_orders_chains_and_shows_status(self):
        text = graph_view.render(DEFINITION, RUNTIME, "getting-started-server")
        self.assertTrue(text.startswith("Graph getting-started-server (revision 7)"))
        names = [line.split()[0] for line in text.splitlines() if line.startswith("  ") and
                 not line.startswith("  (") and "->" not in line]
        self.assertEqual(names, ["my-postgres-bootstrap", "my-postgres", "all-messages",
                                 "message-counts", "log-reaction"])
        self.assertIn("message-counts         continuous query    Error", text)
        self.assertIn("(1 Server-owned component(s) hidden)", text)
        self.assertIn("  my-postgres-bootstrap -> my-postgres  (bootstrap)", text)
        self.assertIn("  message-counts -> log-reaction\n", text + "\n")

    def test_a_component_not_yet_running_has_no_status(self):
        text = graph_view.render(DEFINITION, runtime(), None)
        self.assertIn("all-messages           continuous model    -", text)


if __name__ == "__main__":
    unittest.main()
