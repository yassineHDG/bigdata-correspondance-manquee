"""Publish alerts and their deduplication keys in one Kafka transaction."""

from itertools import islice

from confluent_kafka import Consumer, KafkaError, KafkaException, OFFSET_BEGINNING, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, ConfigResource, NewTopic

ALERT_TOPIC = "alertes"
LEDGER_TOPIC = "alertes-publication"
TRANSACTION_ID = "vols-alertes-publisher"
TRANSACTION_SIZE = 100


def ensure_topics(bootstrap_server):
    admin = AdminClient({"bootstrap.servers": bootstrap_server})
    topics = admin.list_topics(timeout=10).topics
    if ALERT_TOPIC not in topics or len(topics[ALERT_TOPIC].partitions) != 1:
        raise ValueError(f"Expected the existing single-partition topic {ALERT_TOPIC}")
    if LEDGER_TOPIC not in topics:
        try:
            admin.create_topics([NewTopic(LEDGER_TOPIC, num_partitions=1, replication_factor=1,
                                          config={"cleanup.policy": "compact"})])[LEDGER_TOPIC].result(15)
        except KafkaException as error:
            if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise
    resource = ConfigResource(ConfigResource.Type.TOPIC, LEDGER_TOPIC)
    config = admin.describe_configs([resource])[resource].result(10)
    if config["cleanup.policy"].value != "compact":
        raise ValueError(f"{LEDGER_TOPIC} must use only log compaction")
    if len(admin.list_topics(topic=LEDGER_TOPIC, timeout=10).topics[LEDGER_TOPIC].partitions) != 1:
        raise ValueError(f"{LEDGER_TOPIC} must have one partition")


class KafkaAlerts:
    """The SQLite index is disposable; the committed Kafka ledger is authoritative."""

    def __init__(self, bootstrap_server, database):
        ensure_topics(bootstrap_server)
        self.index = database
        self.index.execute("CREATE TABLE published (alert_id TEXT PRIMARY KEY)")
        self.producer = Producer({
            "bootstrap.servers": bootstrap_server,
            "transactional.id": TRANSACTION_ID,
            "enable.idempotence": True,
        })
        # Fence earlier publisher instances and resolve any transaction left in flight
        # before taking the committed view of the ledger.
        self.producer.init_transactions(30)
        consumer = Consumer({
            "bootstrap.servers": bootstrap_server,
            "group.id": "vols-alertes-publication-reader",
            "enable.auto.commit": False,
            "enable.partition.eof": True,
            "isolation.level": "read_committed",
            "allow.auto.create.topics": False,
        })
        try:
            consumer.assign([TopicPartition(LEDGER_TOPIC, 0, OFFSET_BEGINNING)])
            self.index.executemany("INSERT OR IGNORE INTO published VALUES (?)", self._read_keys(consumer))
            self.index.commit()
        finally:
            consumer.close()

    @staticmethod
    def _read_keys(consumer):
        while True:
            message = consumer.poll(30)
            if message is None:
                raise TimeoutError("Timed out reading the Kafka publication ledger")
            if (error := message.error()) is not None:
                if error.code() == KafkaError._PARTITION_EOF:
                    return
                raise KafkaException(error)
            if message.key() is None or message.value() != b"1":
                raise ValueError("Invalid Kafka publication ledger entry")
            yield (message.key().decode("ascii"),)

    def publish(self, rows):
        """Accept unique Gold rows as an iterator; mark them only after Kafka commits."""
        published = 0
        pending = iter(rows)
        while chunk := list(islice(pending, TRANSACTION_SIZE)):
            unsent = [(key, payload) for key, payload in chunk if self.index.execute(
                "SELECT 1 FROM published WHERE alert_id = ?", (key,),
            ).fetchone() is None]
            if not unsent:
                continue
            self.producer.begin_transaction()
            for key, payload in unsent:
                self.producer.produce(ALERT_TOPIC, key=key, value=payload)
                self.producer.produce(LEDGER_TOPIC, key=key, value="1")
            # A failed or ambiguous commit must stop the job. The next init_transactions()
            # resolves it; the ledger then says whether the alerts were committed.
            self.producer.commit_transaction(30)
            self.index.executemany("INSERT INTO published VALUES (?)", ((key,) for key, _ in unsent))
            self.index.commit()
            published += len(unsent)
        return published
