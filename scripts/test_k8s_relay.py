# Copyright 2026 The Drasi Authors.
# Licensed under the Apache License, Version 2.0.

import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import k8s_relay


POD = {"metadata": {"name": "my-app-1", "namespace": "demo", "uid": "u"},
       "spec": {"containers": [{"name": "app", "image": "my-app:0.1"}]},
       "status": {"phase": "Running"}}


class RelayTests(unittest.TestCase):
    def test_pod_events_map_to_http_source_events(self):
        added = k8s_relay.event({"type": "ADDED", "object": POD}, "pods")
        self.assertEqual(added, {"operation": "insert", "element": {
            "type": "node", "id": "demo/my-app-1", "labels": ["Pod"], "properties": {
                "name": "my-app-1", "namespace": "demo", "phase": "Running",
                "containers": [{"name": "app", "image": "my-app:0.1"}]}}})
        self.assertEqual(k8s_relay.event({"type": "MODIFIED", "object": POD}, "pods")["operation"],
                         "update")
        self.assertEqual(k8s_relay.event({"type": "DELETED", "object": POD}, "pods"),
                         {"operation": "delete", "id": "demo/my-app-1", "labels": ["Pod"]})
        self.assertIsNone(k8s_relay.event({"type": "BOOKMARK", "object": POD}, "pods"))

    def test_deployment_keeps_its_labels(self):
        deployment = {"metadata": {"name": "checkout", "namespace": "store",
                                   "labels": {"version": "v41"}}, "spec": {"replicas": 1}}
        properties = k8s_relay.event({"type": "ADDED", "object": deployment},
                                     "deployments")["element"]["properties"]
        self.assertEqual(properties, {"name": "checkout", "namespace": "store",
                                      "labels": {"version": "v41"}, "replicas": 1})

    def test_decodes_pretty_printed_documents_across_lines(self):
        documents = [{"type": "ADDED", "object": POD}, {"type": "DELETED", "object": POD}]
        text = "".join(json.dumps(document, indent=4) + "\n" for document in documents)
        self.assertEqual(list(k8s_relay.decode(io.StringIO(text))), documents)
        with self.assertRaisesRegex(ValueError, "ended inside"):
            list(k8s_relay.decode(io.StringIO('{"type": "ADDED"')))

    def test_sigterm_also_stops_the_watch(self):
        with tempfile.TemporaryDirectory() as directory:
            pidfile = Path(directory) / "watch.pid"
            watch = ("import os, time; open(os.environ['PIDFILE'], 'w').write(str(os.getpid())); "
                     "time.sleep(60)")
            relay = subprocess.Popen(
                [sys.executable, str(Path(k8s_relay.__file__)), "--resource", "pods",
                 "--push-url", "http://127.0.0.1:9/", "--", sys.executable, "-c", watch],
                env=dict(os.environ, PIDFILE=str(pidfile)))
            deadline = time.monotonic() + 20
            while not (pidfile.exists() and pidfile.read_text()):
                self.assertLess(time.monotonic(), deadline, "the watch did not start")
                time.sleep(0.1)
            relay.send_signal(signal.SIGTERM)
            self.assertEqual(relay.wait(timeout=20), 0)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pidfile.read_text()), 0)


if __name__ == "__main__":
    unittest.main()
