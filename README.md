# Grafana with git-friendly, two-way dashboard sync

Dashboards live as JSON files in [`dashboards/`](dashboards/) and stay in sync
with a running Grafana in **both** directions, using Grafana 12+'s new
provisioning system (the engine behind Git Sync, pointed at a mounted local
path instead of GitHub — no remote or webhook needed):

- **File → Grafana**: the repository connection pulls the directory on a
  ~60 second cycle, so edits to the JSON (e.g. after a `git pull`) appear in
  Grafana.
- **Grafana → file**: pressing **Save** in the UI writes the dashboard
  straight back to its JSON file — no sidecar, no export script. The save
  dialog even shows which file it's writing to.

## Usage

```sh
docker compose up -d
```

Open http://localhost:3000 (admin / admin), edit the **Example Dashboard**,
press **Save**. The file updates immediately:

```sh
git diff dashboards/
git add dashboards/ && git commit -m "Update dashboard"
```

Dashboards created new in the UI get their own file. To delete a dashboard,
delete its JSON file; Grafana removes it on the next sync.

## How it fits together

- [`docker-compose.yml`](docker-compose.yml) — Grafana 13 with:
  - `GF_FEATURE_TOGGLES_ENABLE=provisioning,kubernetesDashboards` — the new
    provisioning system (default-on in v13+, needed explicitly on v12.x);
  - `GF_PATHS_PERMITTED_PROVISIONING_PATHS=git-dashboards/` — allowlists the
    directory (relative to Grafana's working dir `/usr/share/grafana`, where
    `./dashboards` is mounted);
  - a one-shot `provisioning-setup` container that registers the directory as
    a repository connection via the provisioning API.
- [`setup/create-repository.sh`](setup/create-repository.sh) — the bootstrap
  call. It does exactly what **Administration → Provisioning → Configure
  file provisioning** does in the UI; use the UI instead if you prefer
  clicking through it once.
- [`dashboards/example.json`](dashboards/example.json) — the dashboard, in
  Grafana's resource format (`apiVersion: dashboard.grafana.app/v2`, content
  under `spec:`). Classic dashboard JSON is accepted on first import and
  converted to this format on first save from the UI.

You can watch sync state under **Administration → Provisioning**, or force a
pull instead of waiting for the interval:

```sh
curl -u admin:admin -H 'Content-Type: application/json' \
  -X POST http://localhost:3000/apis/provisioning.grafana.app/v0alpha1/namespaces/default/repositories/git-dashboards/jobs \
  -d '{"action": "pull", "pull": {}}'
```

## Caveats

- The provisioning system is **experimental** (Grafana 12/13): the
  `provisioning.grafana.app/v0alpha1` API used by the bootstrap script may
  change between releases. The UI setup path is the stable-ish alternative.
- File → Grafana sync runs on a ~60s cycle for local paths (UI saves hit the
  file instantly). If both sides change in the same window, the repository
  (file) side wins on the next pull.
- `folderless` sync maps the whole instance to the flat directory. Use
  `"target": "folder"` in the bootstrap script to sync into a single Grafana
  folder instead, and note that full-instance sync blocks creating alerts
  and library panels.
- Not available on Grafana Cloud (it has Git Sync to GitHub instead).
- The example uses admin/admin basic auth for bootstrap — swap in a
  service-account token for anything beyond local use.
