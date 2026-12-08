import pytest

from scripts import check_kafka


@pytest.mark.parametrize(
    ("counts", "invalid_field"),
    [
        ("PartitionCount: 10\tReplicationFactor: 2", "PartitionCount"),
        ("PartitionCount: 1\tReplicationFactor: 2", "ReplicationFactor"),
        ("ReplicationFactor: 1", "PartitionCount"),
        ("PartitionCount: 1", "ReplicationFactor"),
    ],
)
def test_rejects_unexpected_or_missing_topic_counts(monkeypatch, counts, invalid_field):
    def describe(tool, *args):
        assert (tool, *args) == ("topics", "--describe", "--topic", "vols")
        return f"Topic: vols\t{counts}\tConfigs:\n"

    monkeypatch.setattr(check_kafka, "kafka", describe)

    with pytest.raises(RuntimeError, match=rf"expected {invalid_field}: 1"):
        check_kafka.main()
