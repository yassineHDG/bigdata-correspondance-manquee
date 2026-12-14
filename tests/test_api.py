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
