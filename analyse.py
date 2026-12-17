#!/usr/bin/env python3
"""Turn the collected data into the figures of "Estado del self-hosting 2027".

  analyse.py <data dir> [--until 2026-12-31]

Reads latest_official.json, releases.json(.gz), hub.json and endoflife-full.json(.gz)
from <data dir> and writes there:
  summary.json   every figure the report quotes
  jumps.csv      one row per major version jump
  images.csv     one row per image (group, source, jumps, latest state, pulls)
  eol_2027.csv   versions whose end of support falls in 2027

A major jump is an increase of the first version number:
  official images  the version `latest` points to, per official-images merge date;
  other images     the first stable GitHub release with a higher first number.
Calendar-versioned projects (CALENDAR) are excluded from jumps; 0.x projects that
never reached 1.0 are listed apart. RENUMBERED marks scheme changes kept in the count.
"""
from __future__ import annotations
import csv, gzip, json, re, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
CALENDAR = {"cloudflared", "pi-hole", "clickhouse", "home-assistant", "bookstack", "collabora",
            "esphome", "ubuntu", "neo4j", "authentik", "nocodb", "sonarqube"}
RENUMBERED = {"mysql", "gitea"}
PRE = re.compile(r"(rc|beta|alpha|dev|pre|nightly|canary|test|snapshot|preview)", re.I)


def load(d: Path, name: str):
    p = d / name
    if not p.exists():
        p = d / (name + ".gz")
        return json.load(gzip.open(p))
    return json.loads(p.read_text())


def ver(tag: str):
    """(major, minor, patch) of a release tag, or None for pre-releases and odd tags."""
    if not tag or PRE.search(tag):
        return None
    m = re.search(r"(?<![\d.])v?(\d+)\.(\d+)(?:\.(\d+))?", tag)
    return tuple(int(x or 0) for x in m.groups()) if m else None


def best(tag: str, name: str | None):
    """Highest version a release announces: some projects ship two lines in one
    release ("Release v1.76.0 / v2.13.0", Jaeger), so the tag alone is not enough."""
    vs = [ver(tag)] + [ver(m) for m in re.findall(r"v?\d+\.\d+(?:\.\d+)?", name or "") if not PRE.search(name or "")]
    vs = [v for v in vs if v]
    return max(vs) if vs else None


def major(v):
    return (v or "").lstrip("v").split(".")[0]


def images():
    """The report's image list (images.json, next to this script)."""
    return json.loads((Path(__file__).resolve().parent / "images.json").read_text())["images"]


def main(d: Path, since: str, until: str):
    off = load(d, "latest_official.json")["data"]
    rel = load(d, "releases.json")["data"]
    hub = load(d, "hub.json")["data"]
    eol = load(d, "endoflife-full.json")["result"]
    rows, jumps, zero = [], [], []
    for r in images():
        p, img = r["project"], r.get("image") or "library/" + r["official"]
        h = hub.get(img) or {}
        lat = h.get("latest") or {}
        js, src = [], "official" if r.get("official") else "github"
        if p in CALENDAR:
            src = "calendar"
        elif r.get("official"):
            o = off.get(r["official"], {})
            for c in o.get("changes", []):
                if c["from"] and c["to"] and major(c["from"]) != major(c["to"]) and since <= c["at"][:10] <= until:
                    js.append((c["at"][:10], major(c["from"]), major(c["to"]), c["to"]))
        elif r["repo"] and r["repo"] in rel:
            rs = sorted((x["at"], best(x["tag"], x["name"]), x["tag"]) for x in rel[r["repo"]]["releases"]
                        if not x["pre"] and x["at"] and ver(x["tag"]))
            top = max((x[1][0] for x in rs if x[0][:10] < since), default=None)
            for at, v, tag in rs:
                if since <= at[:10] <= until and top is not None and v[0] > top:
                    js.append((at[:10], str(top), str(v[0]), tag))
                if at[:10] <= until:
                    top = max(top if top is not None else v[0], v[0])
            if top == 0:
                zero.append(p)
        else:
            src = "none"
        for j in js:
            jumps.append({"project": p, "image": img, "group": r["group"], "date": j[0],
                          "from": j[1], "to": j[2], "release": j[3], "source": src,
                          "renumbered": p in RENUMBERED})
        rows.append({"project": p, "image": img, "group": r["group"], "source": src,
                     "jumps": len(js), "has_latest": bool(lat) if h else None,
                     "latest_same_as": " ".join(lat.get("same_digest", [])[:4]),
                     "pull_count": h.get("pull_count"),
                     "archived": (rel.get(r["repo"]) or {}).get("archived") if r["repo"] else None})
    counted = [x for x in rows if x["source"] in ("official", "github", "calendar")]
    jumped = {j["project"] for j in jumps}
    groups = Counter(x["group"] for x in counted)
    g_jump = Counter(x["group"] for x in counted if x["project"] in jumped)
    names = {}
    for j in jumps:
        names.setdefault(j["group"], set()).add(j["project"])
    months = Counter(j["date"][:7] for j in jumps)
    pulls = Counter()
    for x in rows:
        pulls[x["group"]] += x["pull_count"] or 0
    wanted = set()
    for x in images():
        wanted.add(x["project"])
    eol_rows = []
    known = {e["name"]: e for e in eol}
    alias = {a: e["name"] for e in eol for a in e.get("aliases", [])}
    ep = set(json.loads((HERE / "images.json").read_text())["eol_products"]) | wanted
    for n in sorted(ep):
        k = n if n in known else alias.get(n)
        if not k:
            continue
        for rr in known[k]["releases"]:
            e = rr.get("eolFrom")
            if e and "2027-01-01" <= e <= "2027-12-31":
                eol_rows.append({"date": e, "product": k, "release": rr["name"]})
    eol_rows = sorted({(x["date"], x["product"], x["release"]): x for x in eol_rows}.values(),
                      key=lambda x: (x["date"], x["product"]))
    no_latest = sorted(x["image"] for x in rows if x["has_latest"] is False)
    summary = {
        "window": [since, until],
        "images": len(rows), "counted": len(counted), "official": sum(1 for x in rows if x["source"] == "official"),
        "calendar_excluded": sorted(x["project"] for x in rows if x["source"] == "calendar"),
        "no_data": sorted(x["project"] for x in rows if x["source"] == "none"),
        "zero_x": sorted(zero),
        "jumps": len(jumps), "images_with_jump": len(jumped),
        "share": round(len(jumped) / len(counted), 3),
        "jumps_without_renumbering": sum(1 for j in jumps if not j["renumbered"]),
        "images_without_renumbering": len({j["project"] for j in jumps if not j["renumbered"]}),
        "by_month": {m: months.get(m, 0) for m in [f"{since[:4]}-{i:02d}" for i in range(1, 13)]},
        "by_group": {g: {"images": groups[g], "with_jump": g_jump[g], "which": sorted(names.get(g, []))}
                     for g in sorted(groups, key=lambda g: (-g_jump[g], -groups[g]))},
        "no_latest_on_hub": no_latest,
        "archived": sorted(x["project"] for x in rows if x["archived"]),
        "pulls_total": sum(pulls.values()), "pulls_by_group": dict(pulls.most_common()),
        "eol_2027": {"versions": len(eol_rows), "products": len({x["product"] for x in eol_rows})},
    }
    (d / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    for name, data in (("jumps.csv", sorted(jumps, key=lambda j: (j["date"], j["project"]))),
                       ("images.csv", rows), ("eol_2027.csv", eol_rows)):
        with open(d / name, "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(data[0]))
            wr.writeheader(); wr.writerows(data)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("by_group", "pulls_by_group")}, ensure_ascii=False))


if __name__ == "__main__":
    args = sys.argv[1:]
    until = args[args.index("--until") + 1] if "--until" in args else "2026-12-31"
    main(Path(args[0]), "2026-01-01", until)
