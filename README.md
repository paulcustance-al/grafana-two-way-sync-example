# Grafana with git-friendly, two-way dashboard sync

Dashboards live as JSON files in [`dashboards/`](dashboards/) and stay in sync
with a running Grafana in **both** directions:

- **File → Grafana**: Grafana's file provisioner re-scans `dashboards/` every
  10 seconds, so edits to the JSON (e.g. after a `git pull`) appear in Grafana.
- **Grafana → file**: the `dashboard-sync` sidecar polls the Grafana API every
  5 seconds and, whenever a dashboard is saved in the UI (its version bumps),
  writes the JSON back to the matching file — ready to `git diff` and commit.

## Usage

```sh
docker compose up -d
```

Open http://localhost:3000 (admin / admin), edit the **Example Dashboard**,
press **Save**. Within a few seconds `dashboards/example.json` updates:

```sh
git diff dashboards/
git add dashboards/ && git commit -m "Update dashboard"
```

Dashboards created new in the UI also get exported as a new file named after
their title. To delete a dashboard, delete its JSON file — Grafana removes it
on the next scan (you can't delete provisioned dashboards from the UI).

## How it fits together

- [`docker-compose.yml`](docker-compose.yml) — Grafana + the sync sidecar.
- [`grafana/provisioning/dashboards/provider.yml`](grafana/provisioning/dashboards/provider.yml)
  — file provisioner with `allowUiUpdates: true` (so Save works in the UI) and
  `updateIntervalSeconds: 10`.
- [`sync/sync.py`](sync/sync.py) — exports on version bumps only, and strips
  the instance-local `id`/`version` fields so the export/import cycle
  converges instead of looping.

## Caveats

- Exported JSON has alphabetically sorted keys (that's how the Grafana API
  returns it), so the very first UI save reorders a hand-written file — a
  one-time noisy diff per dashboard.
- If both the file and the UI are edited within the same few-second window,
  whichever side syncs last wins. In practice: pull, edit in the UI, commit.
- Folders aren't mapped; all dashboards export to the flat `dashboards/`
  directory. Set `foldersFromFilesStructure: true` in the provider and extend
  `sync.py` with `meta.folderTitle` if you need folder support.
- The sidecar uses admin basic auth for simplicity — use a service-account
  token for anything beyond local use.
