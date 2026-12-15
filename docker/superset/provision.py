"""Create the Vols database, dataset, charts and dashboard in a running Superset (idempotent)."""
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = os.environ.get("SUPERSET_URL", "http://127.0.0.1:8088")
DB_URI = os.environ.get("SERVING_DB_URI_FOR_SUPERSET", "postgresql://vols:vols@serving-db:5432/vols")
RATE = {"expressionType": "SQL", "sqlExpression": "SUM(missed_pairs)::float / NULLIF(SUM(labelled_pairs), 0)",
        "label": "taux_ratees"}
# Predicted risk from the October 2024 validation scores only: its own dataset and chart, never mixed with RATE.
HIGH_SHARE = {"expressionType": "SQL", "sqlExpression": "SUM(high_pairs)::float / NULLIF(SUM(scored_pairs), 0)",
              "label": "part_predite_elevee"}
LEVELS_CHART = "Part prédite en risque élevé par hub — octobre 2024 uniquement (validation), test non scoré"
LEVELS_NOTE = (
    "### Risque prédit (scores du modèle), distinct du taux observé de la Gold\n"
    "**Octobre 2024 uniquement (validation), test non scoré.** Source : table `daily_hub_levels`, "
    "agrégée à partir des seuls scores de validation (ni Gold, ni label).\n\n"
    "Bornes figées : **élevé** si score ≥ 0,143 ; **moyen** de 0,07 inclus à 0,143 exclu ; **faible** < 0,07. "
    "Part prédite = paires élevées / paires scorées du hub.")

# Business cost, an after-the-fact demonstration hypothesis (decision 3 of #42), not the origin of the threshold.
FP_WEIGHT, FN_WEIGHT = 1, 6
COST = {"expressionType": "SQL", "sqlExpression": f"SUM(fp) * {FP_WEIGHT} + SUM(fn) * {FN_WEIGHT}",
        "label": "cout_relatif"}
COST_CHART = "Coût relatif à 0,143 (hypothèse FP × 1 + FN × 6, post-hoc) — validation octobre 2024"
COST_NOTE = (
    "### Coût métier : hypothèse de démonstration, posée après coup\n"
    f"Coût relatif = faux positifs × {FP_WEIGHT} + faux négatifs × {FN_WEIGHT}, en unités de fausse alerte : une "
    "correspondance manquée vaut environ 6 fausses alertes, car (1 − 0,143) / 0,143 ≈ 6,0. "
    "**Cette hypothèse ne justifie pas le seuil**, choisi par contrainte (rappel maximal avec une précision d'au moins "
    "0,30). Aucun coût en euros n'est défini.\n\n"
    "Source : table `model_cost_validation`, comptes de la validation d'octobre 2024 du run gelé 2030ee9f au seuil "
    "0,143. Jamais le test.")
DELAY_NOTE = (
    "### Délai entre l'alerte et l'arrivée prévue de l'entrant : non mesurable aujourd'hui\n"
    "Le schéma des alertes (`connection_alerts`) n'a pas d'instant d'émission. **Aucun chiffre n'est affiché.**\n\n"
    "Proposition pour un lot ultérieur : ajouter `emitted_at`, en UTC et en temps événementiel.")
ALTERNATIVES_NOTE = (
    "### Alternatives par correspondance : à consulter dans l'application opérateur (#44)\n"
    "Pas de graphique ici et aucune source factice dans Superset. Les alternatives sont servies par l'API de lecture "
    "(`/api/v1/connections/{id}/alternatives`) depuis `silver_alternatives`, l'extrait figé du rejeu du 1er juillet 2024, "
    "et affichées dans l'écran détail de l'application.\n\n"
    "**Disponibilité non vérifiée** : ce sont des vols postérieurs sur la même route, pas des places disponibles.")
VALIDATION_FILE = Path(__file__).resolve().parents[2] / "config/model_validation_v1.json"


NOTE_CHARS_PER_LINE = 55  # a markdown cell in a ~640 px pane holds about 60 characters per line
NOTE_LINE_PX, NOTE_PARAGRAPH_PX, NOTE_PADDING_PX, GRID_UNIT_PX = 22, 14, 40, 8


def note_height(text):
    """Grid height of a markdown cell, sized for a narrow pane so that no line is cut."""
    paragraphs = [p for p in text.split("\n") if p.strip()]
    lines = sum(math.ceil(len(p) / (NOTE_CHARS_PER_LINE * (0.7 if p.startswith("#") else 1))) for p in paragraphs)
    return math.ceil((lines * NOTE_LINE_PX + len(paragraphs) * NOTE_PARAGRAPH_PX + NOTE_PADDING_PX) / GRID_UNIT_PX)


def percent(value):
    return f"{value * 100:.2f}".replace(".", ",") + " %"


def validation_note(path=VALIDATION_FILE):
    """Precision and recall text from the frozen export, so the figures are never typed by hand."""
    frozen = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        "### Précision et rappel au seuil gelé\n"
        f"**Précision {percent(frozen['precision'])}, rappel {percent(frozen['recall'])}** au seuil "
        f"{str(frozen['threshold']).replace('.', ',')}, {frozen['period']}, run gelé {frozen['run_id'][:8]} "
        f"(modèle v{frozen['model_version']}). **Jamais le test.**\n\n"
        f"Source : `config/model_validation_v1.json`. {frozen['source']}")


def call(method, path, token=None, body=None):
    request = urllib.request.Request(
        BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def find_all(token, resource, column, value):
    """Ids of every object whose column equals value, oldest first.

    The names are compared here, not by a Superset filter: the filter missed names holding "×" or "+",
    so the cost chart was created again on every run.
    """
    ids, page = [], 0
    while True:
        query = urllib.parse.quote(json.dumps({"page": page, "page_size": 100, "columns": ["id", column]}))
        rows = call("GET", f"/api/v1/{resource}/?q={query}", token)["result"]
        ids += [row["id"] for row in rows if row.get(column) == value]
        if len(rows) < 100:
            return sorted(ids)
        page += 1


def find(token, resource, column, value):
    ids = find_all(token, resource, column, value)
    return ids[0] if ids else None


def ensure(token, resource, column, value, body):
    return find(token, resource, column, value) or call("POST", f"/api/v1/{resource}/", token, body)["id"]


def main():
    token = call("POST", "/api/v1/security/login", body={
        "username": "admin", "password": os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin"),
        "provider": "db", "refresh": False})["access_token"]
    database = ensure(token, "database", "database_name", "Vols serving",
                      {"database_name": "Vols serving", "sqlalchemy_uri": DB_URI})
    dataset = ensure(token, "dataset", "table_name", "daily_hub_risk",
                     {"database": database, "schema": "public", "table_name": "daily_hub_risk"})
    dashboard = ensure(token, "dashboard", "dashboard_title", "Vols - dashboard métier",
                       {"dashboard_title": "Vols - dashboard métier", "published": True})
    charts = {
        "Taux de correspondances ratées par jour et par aéroport": ("echarts_timeseries_bar", {
            "x_axis": "day", "metrics": [RATE], "groupby": ["hub"], "time_grain_sqla": "P1D"}),
        "Taux de correspondances ratées (total)": ("big_number_total", {"metric": RATE, "y_axis_format": ".2%"}),
    }
    ids = {name: chart(token, dashboard, dataset, name, viz, params) for name, (viz, params) in charts.items()}
    rows = [[(ids[name], 6) for name in charts]]
    try:
        levels = ensure(token, "dataset", "table_name", "daily_hub_levels",
                        {"database": database, "schema": "public", "table_name": "daily_hub_levels"})
    except urllib.error.HTTPError as error:  # table not exported: keep the observed-rate panels only
        print(f"daily_hub_levels skipped (run export_serving --scores first): HTTP {error.code}")
    else:
        levels_chart = chart(token, dashboard, levels, LEVELS_CHART, "echarts_timeseries_bar", {
            "x_axis": "hub", "metrics": [HIGH_SHARE], "groupby": [], "orientation": "horizontal",
            "x_axis_sort": HIGH_SHARE["label"], "x_axis_sort_asc": False, "row_limit": 1000,
            "y_axis_format": ".1%", "show_value": True,
            "adhoc_filters": [{"expressionType": "SIMPLE", "clause": "WHERE", "subject": "split",
                               "operator": "==", "comparator": "valid"}]})
        rows += [[("MARKDOWN", 12)], [(levels_chart, 12)]]
    rows += [[("MARKDOWN:validation", 12)]]
    try:
        cost = ensure(token, "dataset", "table_name", "model_cost_validation",
                      {"database": database, "schema": "public", "table_name": "model_cost_validation"})
    except urllib.error.HTTPError as error:
        print(f"model_cost_validation skipped (run export_serving --cost first): HTTP {error.code}")
    else:
        cost_chart = chart(token, dashboard, cost, COST_CHART, "big_number_total", {"metric": COST, "y_axis_format": ",d"})
        rows += [[("MARKDOWN:cost", 12)], [(cost_chart, 12)]]
    rows += [[("MARKDOWN:delay", 12)], [("MARKDOWN:alternatives", 12)]]
    call("PUT", f"/api/v1/dashboard/{dashboard}", token, {"position_json": json.dumps(layout(rows))})
    print(f"{BASE}/superset/dashboard/{dashboard}/")


def chart(token, dashboard, dataset, name, viz, params):
    datasource = {"datasource_id": dataset, "datasource_type": "table"}
    existing = find_all(token, "chart", "slice_name", name)
    for duplicate in existing[1:]:  # copies left by earlier runs: keep the oldest chart
        call("DELETE", f"/api/v1/chart/{duplicate}", token)
        print(f"deleted duplicate chart {duplicate}: {name}")
    return existing[0] if existing else ensure(token, "chart", "slice_name", name, {
        "slice_name": name, "viz_type": viz, "dashboards": [dashboard], **datasource,
        "params": json.dumps({**datasource, "viz_type": viz, **params})})


NOTES = {"levels": lambda: LEVELS_NOTE, "validation": validation_note, "cost": lambda: COST_NOTE,
         "delay": lambda: DELAY_NOTE, "alternatives": lambda: ALTERNATIVES_NOTE}


def layout(rows):
    """Dashboard grid: one row per list, (chart id, "MARKDOWN" or "MARKDOWN:<note>", width out of 12) per cell."""
    position = {"DASHBOARD_VERSION_KEY": "v2", "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
                "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]}}
    for number, cells in enumerate(rows):
        row = f"ROW-{number}"
        position["GRID_ID"]["children"].append(row)
        position[row] = {"type": "ROW", "id": row, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                         "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        for cell, width in cells:
            note = isinstance(cell, str)
            name = "levels" if cell == "MARKDOWN" else str(cell).partition(":")[2]
            key = f"MARKDOWN-{name}" if note else f"CHART-{cell}"
            meta = ({"code": NOTES[name](), "width": width, "height": note_height(NOTES[name]())} if note
                    else {"chartId": cell, "width": width, "height": 60})
            position[row]["children"].append(key)
            position[key] = {"type": "MARKDOWN" if note else "CHART", "id": key, "children": [],
                             "parents": ["ROOT_ID", "GRID_ID", row], "meta": meta}
    return position


if __name__ == "__main__":
    main()
