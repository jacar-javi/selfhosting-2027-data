# State of self-hosting 2027: open data

Data and scripts behind the report **"State of self-hosting 2027: one in four Docker images changed major version in 2026"** on jacar.es:

- English: https://jacar.es/en/state-of-self-hosting-2027-docker-images-major-versions/
- Español: https://jacar.es/estado-self-hosting-2027-imagenes-docker-version-mayor/

Snapshot taken on **17 December 2026**. A refresh with the closing 2026 data is planned for early January 2027.

## Headline figures

| Figure | Value |
|---|---|
| Images in the list | 187 (183 with usable data) |
| Images that changed major version, 1 Jan to 17 Dec 2026 | 45 (25%) |
| Major version jumps | 54 |
| Without the two renumberings (MySQL 9 → 26, Gitea 1.27 → 28) | 52 jumps across 43 images (23%) |
| Busiest month | November, 11 jumps |
| Images with no `latest` tag on Docker Hub | 6 |
| Versions reaching end of support in 2027 | 77, across 34 products |

Every figure is in `data/summary.json`, one row per jump in `data/jumps.csv`.

## What is a major version jump

A change of the first version number (18 → 19, 0 → 1), counted per image:

- **Official images (52)**: the date `latest` moved to a new major version, from the git history of
  [docker-library/official-images](https://github.com/docker-library/official-images) (first-parent
  log of `library/<name>`, parsing the `Tags:` and `SharedTags:` lines).
- **Other images (131)**: the date of the first stable GitHub release whose first number is higher than
  every release before 1 January 2026. Pre-releases are ignored. When one release announces two lines
  (for example "v1.76.0 / v2.13.0"), the higher one counts.

Rules that keep the count conservative:

- Calendar-versioned projects (Home Assistant, Pi-hole, cloudflared, ClickHouse, BookStack, Collabora,
  ESPHome, Neo4j, SonarQube, authentik, NocoDB, Ubuntu) count in the total but cannot jump.
- Projects still on 0.x (18 of them) can break compatibility in a minor release but do not count as a jump.
- Four images have no usable data and are left out of the 183: the three frozen Bitnami images and Plex.

## Files

| File | Content |
|---|---|
| `images.json` | The 187 images: project, Docker Hub image or official name, GitHub repo, category |
| `collect.py` | Downloads the raw data (needs a clone of docker-library/official-images and a `GITHUB_TOKEN`) |
| `analyse.py` | Turns the raw data into `summary.json` and the CSV files |
| `data/latest_official.json` | Every change of `latest` in the official images during 2026 |
| `data/releases.json.gz` | GitHub releases of the non-official projects |
| `data/hub.json` | Docker Hub metadata: pull count, `latest` digest and the version tags that share it |
| `data/endoflife-full.json.gz` | endoflife.date entries (API v1, same day) for the products in the list |
| `data/gsc_queries_by_project.json` | jacar.es Search Console impressions and clicks by project, 18 Sep to 15 Dec 2026 |
| `data/summary.json` | Every figure the report quotes |
| `data/jumps.csv`, `data/images.csv`, `data/eol_2027.csv` | One row per jump, per image and per 2027 end-of-support date |

## Reproduce

```sh
git clone --filter=blob:none https://github.com/docker-library/official-images /tmp/official-images
GITHUB_TOKEN=... python3 collect.py --official-images /tmp/official-images --out data --to 2026-12-31T23:59:59Z
python3 analyse.py data --until 2026-12-31
```

`collect.py` resumes from `data/.cache` if GitHub times out. Python 3.10 or later, standard library only.

## Limits

- For non-official images the date is the GitHub release date, which can be a few days ahead of the image.
- Docker Hub pull counts are cumulative since each repository was created and include CI systems:
  they show scale, not current use. Images published only on ghcr.io or gcr.io have no pull count.
- The list is not a random sample: it is the images that show up most in self-hosting guides.
- The Search Console figures measure one site's visibility, not total search volume.

## Licence

- Data (`data/`, `images.json`): [CC BY 4.0](LICENSE-DATA). Credit "jacar.es, State of self-hosting 2027"
  and link the report.
- Scripts (`collect.py`, `analyse.py`): [MIT](LICENSE).
