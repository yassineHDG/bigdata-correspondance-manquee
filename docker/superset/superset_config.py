import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
# Local demo only: the port is published on 127.0.0.1.
WTF_CSRF_ENABLED = False
# French number format on every chart: 1 642 551 and 7,9 %, not 1,642,551 and 7.9%.
D3_FORMAT = {"decimal": ",", "thousands": "\u202f", "grouping": [3], "currency": ["", "\u00a0€"]}
