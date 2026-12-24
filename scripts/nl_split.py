#!/usr/bin/env python3
"""
Bütün Hollanda dosyasını (gvb_preprocess.py --agency ALL) telefona uygun parçalara böler.

Her durak en yakın bölge merkezine aittir; bir bölgenin dosyasında orada en az bir durağı olan bütün hatlar (şirketten
bağımsız, baştan sona) vardır. Komşu bölgeler bu yüzden örtüşür ve sınırda hiçbir hat kesilmez.

  python3 scripts/nl_split.py nl.json public/nl      -> public/nl/<bölge>.json, index.json, lines.json
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys

# Bölgeler: kimlik (yalnızca küçük harf), ad, merkez
AREAS = [
    ("amsterdam", "Amsterdam", 52.365, 4.900), ("purmerend", "Purmerend", 52.505, 4.950), ("haarlem", "Haarlem", 52.381, 4.637),
    ("alkmaar", "Alkmaar", 52.632, 4.750), ("hoorn", "Hoorn", 52.650, 5.070), ("denhelder", "Den Helder", 52.930, 4.780),
    ("leiden", "Leiden", 52.166, 4.482), ("denhaag", "Den Haag", 52.070, 4.310), ("rotterdam", "Rotterdam", 51.920, 4.480),
    ("gouda", "Gouda", 52.015, 4.710), ("dordrecht", "Dordrecht", 51.807, 4.690), ("utrecht", "Utrecht", 52.090, 5.115),
    ("hilversum", "Hilversum", 52.226, 5.180), ("almere", "Almere", 52.370, 5.222), ("lelystad", "Lelystad", 52.540, 5.560),
    ("amersfoort", "Amersfoort", 52.154, 5.390), ("ede", "Ede", 52.040, 5.660), ("apeldoorn", "Apeldoorn", 52.214, 5.970),
    ("zwolle", "Zwolle", 52.510, 6.095), ("enschede", "Enschede", 52.250, 6.800), ("doetinchem", "Doetinchem", 51.965, 6.320),
    ("arnhem", "Arnhem", 51.985, 5.900), ("nijmegen", "Nijmegen", 51.840, 5.855), ("tiel", "Tiel", 51.885, 5.400),
    ("denbosch", "Den Bosch", 51.690, 5.300), ("eindhoven", "Eindhoven", 51.440, 5.480), ("tilburg", "Tilburg", 51.560, 5.085),
    ("breda", "Breda", 51.590, 4.780), ("roosendaal", "Roosendaal", 51.530, 4.400), ("middelburg", "Middelburg", 51.470, 3.750),
    ("venlo", "Venlo", 51.400, 6.130), ("roermond", "Roermond", 51.200, 5.950), ("maastricht", "Maastricht", 50.880, 5.850),
    ("leeuwarden", "Leeuwarden", 53.200, 5.800), ("heerenveen", "Heerenveen", 52.960, 5.850), ("groningen", "Groningen", 53.215, 6.565),
    ("assen", "Assen", 52.990, 6.520), ("emmen", "Emmen", 52.780, 6.880),
]


def main() -> int:
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    d = json.load(open(src, encoding="utf-8"))
    kx = 111.2 * math.cos(math.radians(52.2))

    def area_of(lat: float, lon: float) -> int:
        return min(range(len(AREAS)), key=lambda i: ((lat - AREAS[i][2]) * 111.2) ** 2 + ((lon - AREAS[i][3]) * kx) ** 2)

    stop_area = [area_of(s["lat"], s["lon"]) for s in d["stops"]]
    routes_in: list[set[int]] = [set() for _ in AREAS]
    for p in d["patterns"]:
        for i in {stop_area[s] for s in p["st"]}:
            routes_in[i].add(p["r"])

    trips_of: dict[int, list[str]] = {}
    for tid, p in d["trips"].items():
        trips_of.setdefault(p, []).append(tid)

    index, lines = [], {}
    for i, (key, name, lat, lon) in enumerate(AREAS):
        routes = sorted(routes_in[i])
        r_new = {r: n for n, r in enumerate(routes)}
        pats = [n for n, p in enumerate(d["patterns"]) if p["r"] in r_new]
        p_new = {p: n for n, p in enumerate(pats)}
        stops = sorted({s for p in pats for s in d["patterns"][p]["st"]})
        s_new = {s: n for n, s in enumerate(stops)}
        shapes = sorted({d["patterns"][p]["s"] for p in pats if d["patterns"][p]["s"] >= 0})
        h_new = {s: n for n, s in enumerate(shapes)}
        sched = {}
        for day, v in d["sched"].items():
            ps, ss = [], []
            for p, t in zip(v["p"], v["s"]):
                n = p_new.get(p)
                if n is not None:
                    ps.append(n)
                    ss.append(t)
            sched[day] = {"p": ps, "s": ss}
        lines[key] = sorted({code for r in routes for code in d["routes"][r]["ln"]})
        res = {
            "version": 1, "generated": d["generated"], "source": d["source"], "agency": key,
            "validFrom": d["validFrom"], "validTo": d["validTo"],
            "routes": [{k: v for k, v in d["routes"][r].items() if k != "ln"} for r in routes],
            "stops": [d["stops"][s] for s in stops],
            "shapes": [d["shapes"][s] for s in shapes],
            "patterns": [{**d["patterns"][p], "r": r_new[d["patterns"][p]["r"]], "s": h_new.get(d["patterns"][p]["s"], -1),
                          "st": [s_new[s] for s in d["patterns"][p]["st"]]} for p in pats],
            "trips": {tid: p_new[p] for p in pats for tid in trips_of.get(p, ())},
            "sched": sched,
        }
        raw = json.dumps(res, ensure_ascii=False, separators=(",", ":")).encode()
        # Bu bölgenin kendi alanı küçükse de hat sayısı sıfır olamaz: bozuk veri yayımlanmasın
        assert routes and len(res["trips"]) > 200 and len(sched) >= 7, f"{key}: too little data"
        with open(os.path.join(out, key + ".json"), "wb") as f:
            f.write(raw)
        meta = {"generated": d["generated"], "validTo": d["validTo"], "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        json.dump({"version": 1, "validFrom": d["validFrom"], **meta}, open(os.path.join(out, f"version-{key}.json"), "w"))
        index.append({"id": key, "name": name, "lat": lat, "lon": lon, **meta})
        print(f"{key:11} {len(routes):4} routes {len(stops):5} stops {len(res['trips']):6} trips {len(raw) / 1e6:5.2f} MB")
    json.dump({"generated": d["generated"], "areas": index}, open(os.path.join(out, "index.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump(lines, open(os.path.join(out, "lines.json"), "w"), separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
