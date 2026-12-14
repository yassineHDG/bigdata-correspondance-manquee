"""Read-only API tests. Tables are built here from fixed rows (test data, never shown in a demo)."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from api.main import create_app

RUN = "2030ee9f0c6c4d3d947d617a0e256c92"
T0 = datetime(2024, 7, 1, 12, 0, tzinfo=timezone.utc)
# (id, hub, minutes after T0, score): boundaries and a tie on purpose.
ROWS = [
    ("c01", "ATL", 0, 0.90), ("c02", "ATL", 1, 0.143), ("c03", "ATL", 2, 0.1429), ("c04", "ATL", 3, 0.07),
    ("c05", "ATL", 4, 0.0699), ("c06", "ORD", 5, 0.50), ("c07", "ORD", 6, 0.50), ("c08", "ORD", 7, 0.10),
    ("c09", "ORD", 8, 0.01), ("c10", "DFW", 9, 0.30), ("c11", "DFW", 10, 0.05), ("c12", "DFW", 11, 0.143),
]


def scores_table(run_id=RUN, threshold=0.143):
    return pa.table({
        "connection_id": [r[0] for r in ROWS],
        "hub": [r[1] for r in ROWS],
        "in_crs_dep_ts_utc": pa.array([T0 + timedelta(minutes=r[2]) for r in ROWS], pa.timestamp("us", "UTC")),
        "raw_score": [r[3] for r in ROWS],
        "score": [r[3] for r in ROWS],
        "decision": pa.array([int(r[3] >= 0.143) for r in ROWS], pa.int32()),
        "model_version": pa.array([1] * len(ROWS), pa.int32()),
        "run_id": [run_id] * len(ROWS),
        "threshold": [threshold] * len(ROWS),
    })


def features_table():
    ids = [r[0] for r in ROWS[:6]]  # c07 and later have no feature row
    return pa.table({
        "connection_id": ids, "in_origin": ["JFK"] * 6, "out_dest": ["LAX"] * 6,
        "in_carrier": ["DL"] * 6, "out_carrier": ["AA"] * 6, "layover_margin_min": [12.0 + i for i in range(6)],
        "sched_layover_min": [57.0] * 6, "mct_min": pa.array([45] * 6, pa.int32()),
        "prev_leg_arrived": pa.array([1, 0, 1, 0, 1, 0], pa.int32()), "route_arr_delay_mean_30d": [4.5] * 6,
        "origin_wx_thunder": pa.array([0, None, 1, 0, 0, 0], pa.int32()),
        # Columns that must never be served as known at decision time.
        "missed": [1] * 6, "in_arr_delay_min": [99.0] * 6,
    })


@pytest.fixture
def data_dir(tmp_path):
    for name, table in (("connection_scores", scores_table()), ("connection_features", features_table())):
        (tmp_path / name).mkdir()
        pq.write_table(table, tmp_path / name / "part-0.parquet")
    return tmp_path


@pytest.fixture
def client(data_dir):
    return TestClient(create_app(data_dir))


def ids(response):
    return [item["connection_id"] for item in response.json()["items"]]


def test_meta(client):
    body = client.get("/api/v1/meta").json()
    assert body["run_id"] == RUN and body["threshold"] == 0.143 and body["medium_min"] == 0.07
    assert body["scores_rows"] == 12 and body["hubs"] == ["ATL", "DFW", "ORD"]
    assert body["tables_present"] == ["connection_scores", "connection_features"]
    assert body["decision_time_max"].startswith("2024-07-01T12:11:00") and body["consistent"] is True


def test_meta_flags_a_foreign_run(tmp_path):
    (tmp_path / "connection_scores").mkdir()
    pq.write_table(scores_table(run_id="other"), tmp_path / "connection_scores" / "p.parquet")
    assert TestClient(create_app(tmp_path)).get("/api/v1/meta").json()["consistent"] is False


def test_sorted_by_score_then_id_with_levels(client):
    items = client.get("/api/v1/connections").json()["items"]
    assert [i["connection_id"] for i in items] == [
        "c01", "c06", "c07", "c10", "c02", "c12", "c03", "c08", "c04", "c05", "c11", "c09"]
    level = {i["connection_id"]: i["level"] for i in items}
    # 0.143 is inclusive for high, 0.07 inclusive for medium.
    assert level["c02"] == "high" and level["c12"] == "high" and level["c03"] == "medium"
    assert level["c04"] == "medium" and level["c05"] == "low"
    assert {i["connection_id"] for i in items if i["alert"]} == {"c01", "c06", "c07", "c10", "c02", "c12"}


def test_filters(client):
    assert ids(client.get("/api/v1/connections", params={"hub": "ORD"})) == ["c06", "c07", "c08", "c09"]
    assert ids(client.get("/api/v1/connections", params={"level": "medium"})) == ["c03", "c08", "c04"]
    assert ids(client.get("/api/v1/connections", params={"level": "low", "hub": "DFW"})) == ["c11"]
    assert client.get("/api/v1/connections", params={"level": "unknown"}).status_code == 422


def test_cursor_pages_cover_everything_once(client):
    seen, cursor = [], None
    while True:
        body = client.get("/api/v1/connections", params={"limit": 5, **({"cursor": cursor} if cursor else {})}).json()
        assert body["total"] == 12
        seen += [i["connection_id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert len(seen) == 12 == len(set(seen))
    assert seen == ids(client.get("/api/v1/connections"))


def test_limit_and_cursor_are_validated(client):
    assert client.get("/api/v1/connections", params={"limit": 201}).status_code == 422
    assert client.get("/api/v1/connections", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/connections", params={"cursor": "not-a-cursor"}).status_code == 422
    assert len(client.get("/api/v1/connections", params={"limit": 200}).json()["items"]) == 12


def test_as_of_is_the_replay_clock(client):
    body = client.get("/api/v1/connections", params={"as_of": "2024-07-01T12:03:00Z"}).json()
    assert sorted(i["connection_id"] for i in body["items"]) == ["c01", "c02", "c03", "c04"]
    naive = client.get("/api/v1/connections", params={"as_of": "2024-07-01T12:03:00"}).json()
    assert naive["items"] == body["items"]
    assert client.get("/api/v1/connections", params={"as_of": "2024-07-01T11:00:00Z"}).json()["items"] == []


def test_features_joined_and_missing_ones_are_null(client):
    by_id = {i["connection_id"]: i for i in client.get("/api/v1/connections").json()["items"]}
    assert by_id["c01"]["in_origin"] == "JFK" and by_id["c01"]["layover_margin_min"] == 12.0
    assert by_id["c07"]["in_origin"] is None and by_id["c07"]["layover_margin_min"] is None


def test_flights_come_from_the_silver_slice(data_dir, client):
    ids_ = [r[0] for r in ROWS]
    pq.write_table(pa.table({"connection_id": ids_, "in_flight_id": [f"in-{i}" for i in ids_],
                             "out_flight_id": [f"out-{i}" for i in ids_]}),
                   _folder(data_dir, "silver_connections") / "p.parquet")
    flights = [(f"{d}-{i}", "DL" if d == "in" else "AA", "10" + str(n), "JFK", "ATL")
               for n, i in enumerate(ids_) for d in ("in", "out") if not (d == "out" and i == "c02")]
    pq.write_table(pa.table({
        "flight_id": [f[0] for f in flights], "reporting_airline": [f[1] for f in flights],
        "flight_number": [f[2] for f in flights], "origin": [f[3] for f in flights], "dest": [f[4] for f in flights],
        "crs_dep_ts_utc": pa.array([T0] * len(flights), pa.timestamp("ns")),
        "crs_arr_ts_utc": pa.array([T0 + timedelta(hours=2)] * len(flights), pa.timestamp("ns")),
    }), _folder(data_dir, "silver_flights") / "p.parquet")
    by_id = {i["connection_id"]: i for i in client.get("/api/v1/connections").json()["items"]}
    assert by_id["c01"]["in_flight"]["airline"] == "DL" and by_id["c01"]["out_flight"]["number"] == "100"
    assert by_id["c01"]["in_flight"]["scheduled_departure"] == "2024-07-01T12:00:00Z"
    assert by_id["c02"]["out_flight"] is None  # flight missing from the slice stays null


def _folder(root, name):
    (root / name).mkdir(exist_ok=True)
    return root / name


def _alternatives(root, rows):
    pq.write_table(pa.table({
        "connection_id": [r[0] for r in rows], "flight_id": [r[1] for r in rows],
        "reporting_airline": ["AA"] * len(rows), "flight_number": [r[1][-3:] for r in rows],
        "origin": ["ATL"] * len(rows), "dest": ["LAX"] * len(rows),
        "crs_dep_ts_utc": pa.array([T0 + timedelta(minutes=r[2]) for r in rows], pa.timestamp("ns")),
        "crs_arr_ts_utc": pa.array([T0 + timedelta(minutes=r[2] + 240) for r in rows], pa.timestamp("ns")),
    }), _folder(root, "silver_alternatives") / "p.parquet")


def test_detail_serves_whitelisted_decision_features(client):
    body = client.get("/api/v1/connections/c01").json()
    assert body["connection_id"] == "c01" and body["level"] == "high" and body["layover_margin_min"] == 12.0
    assert body["features"]["sched_layover_min"] == 57.0 and body["features"]["mct_min"] == 45
    assert body["features"]["origin_wx_thunder"] == 0
    assert client.get("/api/v1/connections/c02").json()["features"]["origin_wx_thunder"] is None
    assert not {"missed", "in_arr_delay_min", "raw_score"} & (set(body) | set(body["features"]))
    assert client.get("/api/v1/connections/unknown").status_code == 404


def test_detail_without_a_features_table(tmp_path):
    (tmp_path / "connection_scores").mkdir()
    pq.write_table(scores_table(), tmp_path / "connection_scores" / "p.parquet")
    body = TestClient(create_app(tmp_path)).get("/api/v1/connections/c01").json()
    assert body["features"] == {} and body["in_origin"] is None


def test_alternatives_are_later_flights_by_departure_and_never_verified(data_dir, client):
    _alternatives(data_dir, [("c01", "AA-300", 90), ("c01", "AA-100", 30), ("c01", "AA-200", 60), ("c02", "AA-900", 10)])
    body = client.get("/api/v1/connections/c01/alternatives", params={"limit": 2}).json()
    assert [i["flight_id"] for i in body["items"]] == ["AA-100", "AA-200"]
    assert body["total"] == 3 and body["next_offset"] == 2 and body["availability_verified"] is False
    assert body["source_available"] is True
    last = client.get("/api/v1/connections/c01/alternatives", params={"limit": 2, "offset": 2}).json()
    assert [i["flight_id"] for i in last["items"]] == ["AA-300"] and last["next_offset"] is None
    assert last["items"][0]["scheduled_departure"] == "2024-07-01T13:30:00Z"
    assert client.get("/api/v1/connections/c01/alternatives", params={"limit": 51}).status_code == 422
    assert client.get("/api/v1/connections/unknown/alternatives").status_code == 404


def test_alternatives_without_the_silver_slice_say_so(client):
    body = client.get("/api/v1/connections/c01/alternatives").json()
    assert body["source_available"] is False and body["items"] == [] and body["availability_verified"] is False


def test_importance_export(data_dir, tmp_path):
    export = tmp_path / "importance.json"
    assert TestClient(create_app(data_dir, export)).get("/api/v1/model/importance").status_code == 404
    export.write_text('{"run_id": "r", "model_version": 1, "label": "importance globale du modèle", "source": "s",'
                      ' "families": [{"key": "margin", "label": "Marge", "share": 1.0}]}', encoding="utf-8")
    body = TestClient(create_app(data_dir, export)).get("/api/v1/model/importance").json()
    assert body["label"] == "importance globale du modèle" and body["families"][0]["share"] == 1.0


def test_committed_importance_export_is_consistent():
    root = Path(__file__).resolve().parents[1]
    import json
    data = json.loads((root / "config" / "model_importance_v1.json").read_text(encoding="utf-8"))
    assert round(sum(f["share"] for f in data["families"]), 6) == 1.0
    assert data["run_id"] == RUN and "n'expliquent pas" in data["source"]


def test_hubs_count_levels_with_the_same_bounds_as_the_list(client):
    body = client.get("/api/v1/hubs").json()
    by_hub = {h["hub"]: h for h in body["hubs"]}
    # 0.143 is high, 0.07 is medium, 0.0699 is low.
    assert (by_hub["ATL"]["high"], by_hub["ATL"]["medium"], by_hub["ATL"]["low"]) == (2, 2, 1)
    assert (by_hub["ORD"]["high"], by_hub["ORD"]["medium"], by_hub["ORD"]["low"]) == (2, 1, 1)
    assert (by_hub["DFW"]["high"], by_hub["DFW"]["medium"], by_hub["DFW"]["low"]) == (2, 0, 1)
    assert sum(h["scored"] for h in body["hubs"]) == 12 and body["day"] == "2024-07-01"
    assert by_hub["ATL"]["high_rate"] == pytest.approx(2 / 5)
    # Same counts as the list endpoint, hub by hub.
    for hub, item in by_hub.items():
        listed = client.get("/api/v1/connections", params={"hub": hub, "level": "high", "limit": 200}).json()["items"]
        assert len(listed) == item["high"]


def test_hubs_are_sorted_by_predicted_share_then_code(client):
    rates = [(h["high_rate"], h["hub"]) for h in client.get("/api/v1/hubs").json()["hubs"]]
    assert [h for _, h in rates] == ["DFW", "ORD", "ATL"]


def test_hubs_context_columns_are_means_known_at_decision_time_or_null(client):
    by_hub = {h["hub"]: h for h in client.get("/api/v1/hubs").json()["hubs"]}
    assert by_hub["ATL"]["mean_route_arr_delay_min"] == 4.5
    assert by_hub["DFW"]["mean_route_arr_delay_min"] is None  # no feature row: null, never zero
    assert by_hub["ATL"]["mean_hub_dep_late_rate"] is None  # column absent from the fixture
    assert "missed" not in by_hub["ATL"] and "raw_score" not in by_hub["ATL"]


def test_hubs_follow_the_replay_clock(client):
    early = client.get("/api/v1/hubs", params={"as_of": "2024-07-01T12:02:00Z"}).json()
    assert sum(h["scored"] for h in early["hubs"]) == 3
    assert early["window_end"] == "2024-07-01T12:02:00Z"
    assert client.get("/api/v1/hubs", params={"as_of": "2024-07-01T11:00:00Z"}).json()["hubs"] == []


def test_one_hub_and_unknown_hub(client):
    assert client.get("/api/v1/hubs/ORD").json()["scored"] == 4
    assert client.get("/api/v1/hubs/XXX").status_code == 404


def test_alert_counts_come_from_the_alerts_table_when_present(data_dir):
    alerts = scores_table().filter(pa.array([r[3] >= 0.143 for r in ROWS]))
    (data_dir / "connection_alerts").mkdir()
    pq.write_table(alerts, data_dir / "connection_alerts" / "p.parquet")
    body = TestClient(create_app(data_dir)).get("/api/v1/hubs").json()
    assert body["alerts_source"] == "alerts" and {h["hub"]: h["alerts"] for h in body["hubs"]} == {"ATL": 2, "ORD": 2, "DFW": 2}


@pytest.mark.parametrize("method", ["post", "put", "delete"])
@pytest.mark.parametrize("path", ["/api/v1/hubs", "/api/v1/hubs/ATL", "/api/v1/connections/c01", "/api/v1/connections/c01/alternatives", "/api/v1/model/importance"])
def test_new_routes_refuse_writes(client, method, path):
    assert getattr(client, method)(path).status_code == 405


def test_no_label_or_raw_score_is_served(client):
    body = client.get("/api/v1/connections").json()["items"][0]
    assert not {"missed", "in_arr_delay_min", "raw_score"} & set(body)


def test_works_without_a_features_table(tmp_path):
    (tmp_path / "connection_scores").mkdir()
    pq.write_table(scores_table(), tmp_path / "connection_scores" / "p.parquet")
    items = TestClient(create_app(tmp_path)).get("/api/v1/connections").json()["items"]
    assert len(items) == 12 and all(i["in_origin"] is None for i in items)


def test_missing_scores_table_is_503(tmp_path):
    assert TestClient(create_app(tmp_path)).get("/api/v1/connections").status_code == 503


def test_delta_and_parquet_give_the_same_answer(tmp_path, client):
    from deltalake import write_deltalake
    delta = tmp_path / "delta"
    write_deltalake(str(delta / "connection_scores"), scores_table())
    write_deltalake(str(delta / "connection_features"), features_table())
    assert TestClient(create_app(delta)).get("/api/v1/connections").json() == client.get("/api/v1/connections").json()


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
@pytest.mark.parametrize("path", ["/api/v1/meta", "/api/v1/connections"])
def test_writes_are_refused_and_data_is_untouched(client, data_dir, method, path):
    before = sorted((p.name, p.stat().st_mtime_ns) for p in Path(data_dir).rglob("*"))
    assert getattr(client, method)(path).status_code == 405
    client.get("/api/v1/connections")
    assert before == sorted((p.name, p.stat().st_mtime_ns) for p in Path(data_dir).rglob("*"))


def test_api_never_loads_the_model_or_spark():
    root = Path(__file__).resolve().parents[1]
    code = (f"import sys; sys.path.insert(0, {str(root)!r}); import api.main; "
            "assert not {'pyspark', 'mlflow'} & set(sys.modules), 'model stack imported'")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample-gold" / "ml_connection_features"


@pytest.mark.skipif(not SAMPLE.is_dir(), reason="frozen Gold sample not present")
def test_real_sample_features_are_joined(tmp_path):
    """Real Gold sample rows as features; scores are fixed test values, never read from the sample."""
    features = pq.read_table(SAMPLE)
    chosen = features.slice(0, 20)
    ids_ = chosen["connection_id"].to_pylist()
    scores = pa.table({
        "connection_id": ids_, "hub": chosen["hub"], "in_crs_dep_ts_utc": chosen["in_crs_dep_ts_utc"],
        "raw_score": [i / 100 for i in range(20)], "score": [i / 100 for i in range(20)],
        "decision": pa.array([int(i / 100 >= 0.143) for i in range(20)], pa.int32()),
        "model_version": pa.array([1] * 20, pa.int32()), "run_id": [RUN] * 20, "threshold": [0.143] * 20,
    })
    for name, table in (("connection_scores", scores), ("connection_features", features)):
        (tmp_path / name).mkdir()
        pq.write_table(table, tmp_path / name / "p.parquet")
    body = TestClient(create_app(tmp_path)).get("/api/v1/connections", params={"limit": 20}).json()
    assert body["total"] == 20 and all(i["in_origin"] and i["in_carrier"] for i in body["items"])


EXTRACT = Path(os.environ.get("VOLS_API_EXTRACT_DIR", "/nonexistent"))


@pytest.mark.skipif(not (EXTRACT / "connection_scores").is_dir(), reason="set VOLS_API_EXTRACT_DIR to the replay extract (kept outside Git)")
def test_real_replay_extract():
    """Frozen replay extract of 2024-07-01 (kept outside Git): 5 546 scores, 1 041 alerts."""
    client = TestClient(create_app(EXTRACT))
    meta = client.get("/api/v1/meta").json()
    assert meta["scores_rows"] == 5546 and meta["consistent"] is True and meta["run_id"] == RUN
    counts = {lv: client.get("/api/v1/connections", params={"level": lv, "limit": 1}).json()["total"]
              for lv in ("high", "medium", "low")}
    assert sum(counts.values()) == 5546 and counts["high"] == 1041  # one alert per high-level score


def test_validation_export(data_dir, tmp_path):
    export = tmp_path / "validation.json"
    assert TestClient(create_app(data_dir, validation_file=export)).get("/api/v1/model/validation").status_code == 404
    export.write_text('{"run_id": "r", "model_version": 1, "threshold": 0.143, "precision": 0.3003, "recall": 0.482,'
                      ' "period": "p", "source": "s"}', encoding="utf-8")
    body = TestClient(create_app(data_dir, validation_file=export)).get("/api/v1/model/validation").json()
    assert (body["threshold"], body["precision"], body["recall"]) == (0.143, 0.3003, 0.482)


def test_validation_export_matches_the_frozen_run():
    """The committed export belongs to the run and threshold frozen in config/thresholds.yaml."""
    import json
    import yaml
    root = Path(__file__).resolve().parents[1] / "config"
    frozen = yaml.safe_load((root / "thresholds.yaml").read_text(encoding="utf-8"))
    export = json.loads((root / "model_validation_v1.json").read_text(encoding="utf-8"))
    assert export["run_id"] == frozen["run_id"]
    assert export["threshold"] == frozen["threshold"]
    assert export["model_version"] == frozen["model_version"]
