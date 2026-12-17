#!/usr/bin/env python3
"""Collect the primary data for "Estado del self-hosting 2027" (jacar.es).

  GITHUB_TOKEN=… collect.py --official-images <clone> --out <dir> [--from 2026-01-01] [--to 2026-12-31]

Writes one JSON per source, with no interpretation beyond parsing versions:
  latest_official.json  every change of the `latest` tag of the Docker official
                        images, from the git history of docker-library/official-images
                        (merge time of the library/<name> file, UTC).
  releases.json         stable GitHub releases of the other projects.
  hub.json              Docker Hub repository + `latest` tag metadata today.
  endoflife-full.json   the full endoflife.date dump (API v1, products/full).
Image list: images.json, next to this script.
"""
from __future__ import annotations
import argparse, http.client, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

UA = {"User-Agent": "selfhosting-report/1"}


def images():
    """The report's image list (images.json, next to this script)."""
    return json.loads((Path(__file__).resolve().parent / "images.json").read_text())["images"]


def get(url, hdr=None, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(hdr or {})}), timeout=60) as r:
                return json.load(r), r.headers
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, {}
            if e.code in (403, 429, 500, 502, 503, 504) and n < tries - 1:
                time.sleep(15 * (n + 1)); continue
            raise
        except (TimeoutError, urllib.error.URLError, http.client.IncompleteRead, ConnectionError):
            if n == tries - 1: raise
            time.sleep(5)


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout


def latest_of(text):
    """Most specific version tag that shares an entry with `latest` (not a variant)."""
    for block in re.split(r"\n\s*\n", text):
        tags = []
        for m in re.finditer(r"^(?:Shared)?Tags:\s*(.+(?:\n\s+[^:\n]+)*)", block, re.M):
            tags += [t.strip() for t in re.sub(r"\s+", " ", m.group(1)).split(",")]
        if "latest" in tags:
            v = [t for t in tags if re.fullmatch(r"v?\d+(\.\d+)*(-[a-z0-9.-]+)?", t)]
            plain = [t for t in v if re.fullmatch(r"v?\d+(\.\d+)*", t)]
            return max(plain or v, key=lambda t: (t.count("."), len(t)), default=None)
    return None


def official(clone, names, since, until):
    out = {}
    for n in names:
        f = f"library/{n}"
        log = git(clone, "log", "--first-parent", "--reverse", f"--since={since}", f"--until={until}", "--format=%H %cI", "--", f).split("\n")
        before = git(clone, "rev-list", "-1", "--first-parent", f"--before={since}", "HEAD").strip()
        try: start = latest_of(git(clone, "show", f"{before}:{f}"))
        except subprocess.CalledProcessError: start = None
        rows, prev = [], start
        for l in filter(None, log):
            h, d = l.split(" ", 1)
            try: v = latest_of(git(clone, "show", f"{h}:{f}"))
            except subprocess.CalledProcessError: v = None
            if v != prev: rows.append({"at": d, "from": prev, "to": v, "commit": h}); prev = v
        out[n] = {"start": start, "end": prev, "changes": rows}
        print(n, start, "->", prev, len(rows), file=sys.stderr)
    return out


def releases(repos, since, tok, cache=None):
    """Stable and pre-release GitHub releases per repo; `cache` (a dir) makes a rerun resume."""
    out = {}
    for r in repos:
        cf = cache and Path(cache) / (r.replace("/", "__") + ".json")
        if cf and cf.exists():
            out[r] = json.loads(cf.read_text()); continue
        rows, size = [], 100
        while True:
            try:
                rows, page = [], 1
                while page <= 1200 // size:
                    d, _ = get(f"https://api.github.com/repos/{r}/releases?per_page={size}&page={page}", {"Authorization": f"Bearer {tok}"}, tries=2)
                    if not d: break
                    rows += [{"tag": x["tag_name"], "name": x["name"], "at": x["published_at"], "pre": x["prerelease"], "url": x["html_url"]} for x in d if not x["draft"]]
                    if len(d) < size or min(x["published_at"] or "9" for x in d) < since: break
                    page += 1
                break
            except (urllib.error.HTTPError, http.client.IncompleteRead, TimeoutError, urllib.error.URLError):
                if size <= 10: raise
                size //= 3  # very long release notes time GitHub out: ask for fewer per page
        meta, _ = get(f"https://api.github.com/repos/{r}", {"Authorization": f"Bearer {tok}"})
        out[r] = {"archived": meta and meta["archived"], "pushed_at": meta and meta["pushed_at"], "stars": meta and meta["stargazers_count"], "license": meta and (meta["license"] or {}).get("spdx_id"), "releases": rows}
        if cf:
            cf.parent.mkdir(parents=True, exist_ok=True); cf.write_text(json.dumps(out[r]))
        print(r, len(rows), file=sys.stderr)
    return out


def hub(images):
    out = {}
    for i in images:
        m, _ = get(f"https://hub.docker.com/v2/repositories/{i}/"); t, _ = get(f"https://hub.docker.com/v2/repositories/{i}/tags/latest")
        g, _ = get(f"https://hub.docker.com/v2/repositories/{i}/tags?page_size=100&ordering=last_updated")
        dg = t and t.get("digest")
        same = [x["name"] for x in (g or {}).get("results", []) if dg and x.get("digest") == dg and x["name"] != "latest"]
        out[i] = {"exists": bool(m), "pull_count": m and m["pull_count"], "registered": m and m.get("date_registered"), "last_updated": m and m["last_updated"],
                  "tags": g and g["count"], "latest": t and {"digest": dg, "pushed": t.get("tag_last_pushed") or t["last_updated"], "same_digest": same}}
        time.sleep(0.4)
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--official-images", required=True); a.add_argument("--out", required=True)
    a.add_argument("--from", dest="since", default="2026-01-01"); a.add_argument("--to", dest="until", default="2026-12-31T23:59:59Z"); a = a.parse_args()
    w = images()
    o = Path(a.out); o.mkdir(parents=True, exist_ok=True)
    def put(n, d): (o / n).write_text(json.dumps({"collected_at": time.strftime("%FT%TZ", time.gmtime()), "data": d}, indent=1, ensure_ascii=False))
    if not (o / "latest_official.json").exists():
        put("latest_official.json", official(a.official_images, [r["official"] for r in w if r.get("official")], a.since + "T00:00:00Z", a.until))
    put("releases.json", releases([r["repo"] for r in w if r["repo"]], a.since, os.environ["GITHUB_TOKEN"], o / ".cache"))
    put("hub.json", hub([r.get("image") or "library/" + r["official"] for r in w
                     if not (r.get("image") or "").startswith(("ghcr-only/", "gcr-only/"))]))
    eol, _ = get("https://endoflife.date/api/v1/products/full")
    (o / "endoflife-full.json").write_text(json.dumps(eol, ensure_ascii=False))
