"""Export dashboards from Grafana back to JSON files (Grafana -> file direction).

Grafana's file provisioning handles file -> Grafana. This script polls the
Grafana HTTP API and, whenever a dashboard's *version* increases (which is
what a Save in the UI does), rewrites the matching JSON file — so UI edits
land on disk and can be committed to git.

Only reacting to version bumps matters: comparing file vs DB content alone
can't tell which side is newer, and would overwrite a fresh file edit that
the provisioner hasn't imported yet.

The "id" and "version" fields are stripped before writing: they are
instance-local (Grafana bumps "version" on every provisioning import, so
keeping it in the file would cause an infinite import/export loop).
"""

import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

GRAFANA_URL = os.environ.get("GRAFANA_URL", "http://grafana:3000")
DASHBOARD_DIR = os.environ.get("DASHBOARD_DIR", "/dashboards")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "5"))

_auth = base64.b64encode(
    f"{os.environ.get('GRAFANA_USER', 'admin')}:{os.environ.get('GRAFANA_PASSWORD', 'admin')}".encode()
).decode()

# uid -> last version we have seen / exported
known_versions = {}


def api_get(path):
    req = urllib.request.Request(
        GRAFANA_URL + path, headers={"Authorization": f"Basic {_auth}"}
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def clean(dashboard):
    d = dict(dashboard)
    d.pop("id", None)
    d.pop("version", None)
    return d


def slugify(title):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "dashboard"


def find_file(uid):
    """Locate the existing file that holds this uid, if any."""
    for name in sorted(os.listdir(DASHBOARD_DIR)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(DASHBOARD_DIR, name)
        try:
            with open(path) as f:
                if json.load(f).get("uid") == uid:
                    return path
        except (json.JSONDecodeError, OSError):
            continue
    return None


def export(uid, title, dashboard):
    path = find_file(uid) or os.path.join(DASHBOARD_DIR, slugify(title) + ".json")

    on_disk = None
    if os.path.exists(path):
        try:
            with open(path) as f:
                on_disk = clean(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass

    if dashboard != on_disk:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(dashboard, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
        print(f"exported '{title}' -> {os.path.basename(path)}", flush=True)


def sync_once(first_run):
    seen = set()
    for hit in api_get("/api/search?type=dash-db&limit=5000"):
        uid = hit["uid"]
        seen.add(uid)
        full = api_get(f"/api/dashboards/uid/{uid}")["dashboard"]
        version = full.get("version")

        if uid not in known_versions:
            # On startup, files on disk are the source of truth: record the
            # current version without exporting, unless the dashboard has no
            # file at all (created in the UI earlier) — then write one.
            if first_run:
                if find_file(uid) is None:
                    export(uid, hit["title"], clean(full))
            else:
                # Brand-new dashboard created in the UI while we were running
                export(uid, hit["title"], clean(full))
        elif version != known_versions[uid]:
            export(uid, hit["title"], clean(full))

        known_versions[uid] = version

    # Forget dashboards deleted in Grafana (their files stay on disk; delete
    # the file yourself if you want it gone, then also remove it from git).
    for uid in list(known_versions):
        if uid not in seen:
            del known_versions[uid]


def main():
    print(f"watching {GRAFANA_URL}, exporting to {DASHBOARD_DIR}", flush=True)
    first_run = True
    while True:
        try:
            sync_once(first_run)
            first_run = False
        except (urllib.error.URLError, OSError, KeyError, json.JSONDecodeError) as e:
            print(f"sync failed (will retry): {e}", flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
