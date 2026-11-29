#!/usr/bin/env python3
"""Packs the map files of each region into one archive and writes the catalog the phone reads.

  python3 pack.py <country id> <tiles dir> <out dir>

A region is a box in regions.json (west, south, east, north in degrees) and takes every square degree file that
touches it, so neighbours share the files along their border: the phone keeps one copy.
catalog.json is merged over an existing one in <out dir>, one country at a time.
"""
import hashlib
import json
import math
import os
import sys
import tarfile


def main(country_id, tiles, out):
  os.makedirs(out, exist_ok=True)
  here = os.path.dirname(os.path.abspath(__file__))
  country = next(c for c in json.load(open(os.path.join(here, "regions.json")))["countries"] if c["id"] == country_id)
  index = json.load(open(os.path.join(tiles, "index.json")))
  regions = []
  for region in country["regions"]:
    west, south, east, north = region["box"]
    names = sorted(name for name, f in index["files"].items()
                   if math.floor(south) <= f["south"] <= math.floor(north) and math.floor(west) <= f["west"] <= math.floor(east))
    archive = region["id"] + ".tar.gz"
    with tarfile.open(os.path.join(out, archive), "w:gz", compresslevel=9) as tar:
      for name in names:
        tar.add(os.path.join(tiles, name), arcname=name)
    data = open(os.path.join(out, archive), "rb").read()
    regions.append({"id": region["id"], "name": region["name"], "file": archive, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "installed_bytes": sum(index["files"][n]["bytes"] for n in names), "files": names})
    print(f"{archive}: {len(names)} files, {len(data) / 1e6:.1f} MB")
  path = os.path.join(out, "catalog.json")
  catalog = json.load(open(path)) if os.path.exists(path) else {"version": 1, "countries": []}
  catalog["countries"] = [c for c in catalog["countries"] if c["id"] != country_id] + \
                         [{"id": country_id, "name": country["name"], "date": index["date"], "regions": regions}]
  with open(path, "w") as f:
    json.dump(catalog, f)


if __name__ == "__main__":
  main(*sys.argv[1:4])
