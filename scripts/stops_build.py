#!/usr/bin/env python3
"""
Perron numarası -> konum, canlı sunucu için (halt.json).

Arriva (Limburg) duraklara varış ve kalkışı anında bildiriyor ama konumsuz: yalnızca perronun numarasıyla. Sunucu konumu
buradan bulur; yoksa otobüs bir sonraki GPS konumuna kadar (bir dakika) donup sonra sıçrıyor.

  python3 scripts/stops_build.py gtfs-nl.zip nl.json public/halt.json
"""
import csv
import io
import json
import sys
import zipfile

SKIP = {"GVB", "RET", "HTM"}  # kendi numaralarını kullanıyorlar, konumu da gönderiyorlar


def main() -> int:
    src, nl, out = sys.argv[1:4]
    d = json.load(open(nl, encoding="utf-8"))
    used = {d["stops"][s]["id"] for p in d["patterns"] if d["routes"][p["r"]]["ag"] not in SKIP for s in p["st"]}
    res = {}
    with zipfile.ZipFile(src) as z, z.open("stops.txt") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
            q = r.get("stop_ifopt") or ""
            if r["stop_id"] in used and q.startswith("NL:Q:"):
                res[q[5:]] = [round(float(r["stop_lat"]), 5), round(float(r["stop_lon"]), 5)]
    assert len(res) > 15000, f"too few stops: {len(res)}"
    json.dump(res, open(out, "w"), separators=(",", ":"))
    print(f"{len(res)} stops")
    return 0


if __name__ == "__main__":
    sys.exit(main())
