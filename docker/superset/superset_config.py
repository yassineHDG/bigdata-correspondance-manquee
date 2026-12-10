import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
# Local demo only: the port is published on 127.0.0.1.
WTF_CSRF_ENABLED = False
