import os
from pathlib import Path
import psycopg2
ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
def settings(app=False):
    return dict(dbname="vehiclebay", host="127.0.0.1", port=os.getenv("VB_PORT", "55432"), user="vehiclebay_app" if app else "postgres", password=os.environ["VB_APP_PASSWORD" if app else "VB_ADMIN_PASSWORD"])
def connect(app=False):
    return psycopg2.connect(**settings(app))
def sqlfile(cur, name):
    cur.execute((ROOT / name).read_text())
