#!/usr/bin/env python3
# Copyright 2026 The Drasi Authors.
# Licensed under the Apache License, Version 2.0.
"""Relay Kubernetes objects into a Drasi HTTP Source.

These tutorials use an HTTP relay instead of the Kubernetes source plugin.
This relay watches one kind of object with
`kubectl get --watch --output-watch-events -o json` and sends each
change to a `drasi.source/http` through Drasi Server's push route
(`POST /api/v1/instances/<instance>/sources/<source>/push`). The watch starts
with every existing object, so a relay started after Server sends the current
state first, then each later change.

Tutorial helpers start it next to Server:

    python3 k8s_relay.py --resource pods \\
        --push-url http://127.0.0.1:8380/api/v1/instances/<id>/sources/k8s/push \\
        -- kubectl --kubeconfig <file> --context <context> --namespace <namespace>
"""

import argparse
import json
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request


def pod_properties(item):
    """A Pod node: its name, namespace, phase and the image of each container."""
    metadata, spec = item["metadata"], item.get("spec", {})
    return {
        "name": metadata["name"],
        "namespace": metadata.get("namespace", ""),
        "phase": item.get("status", {}).get("phase", ""),
        "containers": [{"name": container["name"], "image": container.get("image", "")}
                       for container in spec.get("containers", [])],
    }


def deployment_properties(item):
    """A Deployment node: its name, namespace, labels and replica count."""
    metadata = item["metadata"]
    return {
        "name": metadata["name"],
        "namespace": metadata.get("namespace", ""),
        "labels": dict(metadata.get("labels") or {}),
        "replicas": item.get("spec", {}).get("replicas", 0),
    }


RESOURCES = {
    "pods": ("Pod", pod_properties),
    "deployments": ("Deployment", deployment_properties),
}
OPERATIONS = {"ADDED": "insert", "MODIFIED": "update", "DELETED": "delete"}


def event(watch, resource):
    """The HTTP Source event for one kubectl watch event, or None to skip it."""
    label, properties = RESOURCES[resource]
    operation = OPERATIONS.get(watch.get("type"))
    item = watch.get("object") or {}
    if operation is None or "metadata" not in item:
        return None
    identifier = f"{item['metadata'].get('namespace', '')}/{item['metadata']['name']}"
    if operation == "delete":
        return {"operation": "delete", "id": identifier, "labels": [label]}
    return {"operation": operation, "element": {
        "type": "node", "id": identifier, "labels": [label], "properties": properties(item)}}


def decode(stream):
    """Yields each JSON value of a text stream of concatenated JSON documents."""
    decoder, buffer = json.JSONDecoder(), ""
    for chunk in iter(lambda: stream.readline(), ""):
        buffer += chunk
        while True:
            text = buffer.lstrip()
            if not text:
                buffer = ""
                break
            try:
                value, end = decoder.raw_decode(text)
            except json.JSONDecodeError:
                buffer = text
                break
            buffer = text[end:]
            yield value
    if buffer.strip():
        raise ValueError(f"kubectl output ended inside a JSON document: {buffer[:80]!r}")


def push(url, body, attempts=30):
    """Posts one event, retrying while the Source is not accepting yet."""
    data = json.dumps(body).encode()
    for attempt in range(attempts):
        request = urllib.request.Request(
            url, data=data, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (502, 503) or attempt == attempts - 1:
                raise RuntimeError(
                    f"Push refused ({error.code}): {error.read().decode(errors='replace')}") from error
        except urllib.error.URLError:
            if attempt == attempts - 1:
                raise
        time.sleep(1)
    raise RuntimeError("Push did not succeed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resource", choices=sorted(RESOURCES), required=True)
    parser.add_argument("--push-url", required=True)
    parser.add_argument("kubectl", nargs=argparse.REMAINDER,
                        help="-- followed by the kubectl command and its connection options")
    args = parser.parse_args(argv)
    command = [item for item in args.kubectl if item != "--"] or ["kubectl"]

    def stop(*_):
        raise KeyboardInterrupt

    # The helpers stop the relay with SIGTERM; the watch must stop with it.
    signal.signal(signal.SIGTERM, stop)
    watch = subprocess.Popen(
        [*command, "get", args.resource, "--watch", "--output-watch-events", "-o", "json"],
        stdout=subprocess.PIPE, text=True)
    try:
        for value in decode(watch.stdout):
            body = event(value, args.resource)
            if body is None:
                continue
            push(args.push_url, body)
            name = body.get("id") or body["element"]["id"]
            print(f"relay: {value['type']} {args.resource} {name}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if watch.poll() is None:
            watch.terminate()
            watch.wait(timeout=10)
    return 0 if watch.returncode in (0, -15, None) else watch.returncode


if __name__ == "__main__":
    sys.exit(main())
