"""Smoke-test the local Kafka profile using a disposable topic."""

import subprocess
from uuid import uuid4


def kafka(tool, *args, message=None):
    return subprocess.run(
        ["docker", "compose", "--profile", "kafka", "exec", "-T", "kafka",
         f"/opt/kafka/bin/kafka-{tool}.sh", "--bootstrap-server", "kafka:29092", *args],
        input=message, text=True, capture_output=True, check=True, timeout=45,
    ).stdout


def main():
    for topic in ("vols", "alertes"):
        description = kafka("topics", "--describe", "--topic", topic)
        if "PartitionCount: 1" not in description or "ReplicationFactor: 1" not in description:
            raise RuntimeError(description)
        print(f"{topic}: 1 partition, 1 replica", flush=True)

    topic = f"smoke-kafka-{uuid4().hex}"
    payload = f"probe-{uuid4().hex}"
    kafka("topics", "--create", "--topic", topic, "--partitions", "1", "--replication-factor", "1")
    try:
        kafka("console-producer", "--topic", topic, "--producer-property", "acks=all", message=payload + "\n")
        received = kafka("console-consumer", "--topic", topic, "--from-beginning",
                         "--max-messages", "1", "--timeout-ms", "15000")
        if received.splitlines() != [payload]:
            raise RuntimeError(f"Unexpected Kafka payload: {received!r}")
        print("Kafka smoke test passed: produced and consumed the same message.")
    finally:
        kafka("topics", "--delete", "--topic", topic)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr or str(error)) from error
