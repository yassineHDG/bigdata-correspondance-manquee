import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_uses_the_provisioned_datasource():
    datasource = yaml.safe_load((ROOT / "monitoring/grafana/provisioning/datasources/prometheus.yml").read_text())
    uid = datasource["datasources"][0]["uid"]
    dashboard = json.loads((ROOT / "monitoring/grafana/dashboards/vols-streaming.json").read_text())
    assert dashboard["panels"]
    assert all(panel["datasource"]["uid"] == uid for panel in dashboard["panels"])


def test_monitoring_services_use_their_own_profile_and_stay_local():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    for name in ("kafka-exporter", "prometheus", "grafana"):
        assert services[name]["profiles"] == ["monitoring"]
    assert all(port.startswith("127.0.0.1:") for port in services["grafana"]["ports"])


def test_prometheus_scrapes_kafka_and_spark():
    config = yaml.safe_load((ROOT / "monitoring/prometheus.yml").read_text())
    assert {job["job_name"] for job in config["scrape_configs"]} == {"kafka", "spark-streaming"}


def test_spark_target_is_configurable():
    config = yaml.safe_load((ROOT / "monitoring/prometheus.yml").read_text())
    spark = next(job for job in config["scrape_configs"] if job["job_name"] == "spark-streaming")
    assert spark["static_configs"][0]["targets"] == ["SPARK_METRICS_TARGET"]
    prometheus = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]["prometheus"]
    assert prometheus["environment"]["SPARK_METRICS_TARGET"].startswith("${SPARK_METRICS_TARGET:-")
    assert "SPARK_METRICS_TARGET" in " ".join(prometheus["entrypoint"])
