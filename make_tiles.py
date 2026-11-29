#!/usr/bin/env python3
"""Turns road ways into the map files the phone reads (selfdrive/mapd/lib/tiles.py), one file per square degree.

  osmium add-locations-to-ways roads.osm.pbf -f opl -o - | python3 make_tiles.py <out dir> [map date]

Only the python standard library is used, so it runs anywhere osmium does. The input is OPL text: ways with the
position of every node on the line.

A file holds every way that touches its square degree, whole, so a way over a border is in both files. Inside, the
degree is cut into cells of 0.025 degrees (about 2.8 by 2.2 km in Melbourne) and each cell lists its ways: the phone
maps the file and reads the few cells around the car, whatever the size of the country that was downloaded.

File: 8 bytes magic, uint32 length of a json header, the header, then the arrays the header names, little endian,
each at a multiple of 8 bytes from the start of the file. In the header "arrays" is {name: [offset, items, type]}:

  way_id q        osm id of way w
  way_box i       4 per way: south, west, north, east, in 1e-7 degrees
  way_node I      ways + 1: the nodes of way w are node_*[way_node[w]:way_node[w + 1]]
  way_tag I       ways + 1: its tags are tag[2 * way_tag[w]:2 * way_tag[w + 1]]
  node_id q, node_lat i, node_lon i     1e-7 degrees, as osm stores them
  tag I           pairs of string numbers: key, value
  str_at I        strings + 1: string s is str[str_at[s]:str_at[s + 1]], utf-8
  str B
  cell_at I       cells + 1: the ways of cell c are cell_way[cell_at[c]:cell_at[c + 1]], c = row * columns + column,
                  rows from the south, columns from the west
  cell_way I
"""
import json
import os
import struct
import sys
from array import array

MAGIC = b"DPMAP\x00\x00\x01"
UNIT = 10 ** 7  # per degree
FILE_UNITS = UNIT  # one degree
CELL_UNITS = UNIT // 40
CELLS = FILE_UNITS // CELL_UNITS
# what mapd leaves out of its query, and the tags it reads
SKIP_HIGHWAY = {"footway", "path", "corridor", "bridleway", "steps", "cycleway", "construction", "bus_guideway",
                "escape", "service", "track"}
KEEP_TAGS = {"highway", "name", "ref", "oneway", "lanes", "junction", "source:maxspeed"}
KEEP_PREFIX = "maxspeed"


def unescape(text):
  if "%" not in text:
    return text
  parts = text.split("%")  # a%20%b: odd parts are hex code points
  return "".join(p if n % 2 == 0 else chr(int(p, 16)) for n, p in enumerate(parts))


def to_units(text):
  return round(float(text) * UNIT)


def cells_of(lats, lons):
  """The (row, column) of every cell the way passes, counted from 0 degrees."""
  found = set()
  prev = None
  for lat, lon in zip(lats, lons):
    cell = (lat // CELL_UNITS, lon // CELL_UNITS)
    found.add(cell)
    if prev is not None and cell != prev_cell:
      # a long piece can cross cells that hold none of its nodes
      steps = max(abs(lat - prev[0]), abs(lon - prev[1])) // (CELL_UNITS // 8) + 1
      for n in range(1, steps):
        found.add(((prev[0] + (lat - prev[0]) * n // steps) // CELL_UNITS,
                   (prev[1] + (lon - prev[1]) * n // steps) // CELL_UNITS))
    prev, prev_cell = (lat, lon), cell
  return found


class MapFile:
  def __init__(self, row, column):
    self.row, self.column = row, column  # degrees of the south west corner
    self.way_id = array("q")
    self.way_box = array("i")
    self.way_node = array("I", [0])
    self.way_tag = array("I", [0])
    self.node_id = array("q")
    self.node_lat = array("i")
    self.node_lon = array("i")
    self.tag = array("I")
    self.strings = {}
    self.cells = {}

  def string(self, text):
    n = self.strings.get(text)
    if n is None:
      n = self.strings[text] = len(self.strings)
    return n

  def add(self, way_id, tags, ids, lats, lons, cells):
    w = len(self.way_id)
    self.way_id.append(way_id)
    self.way_box.extend((min(lats), min(lons), max(lats), max(lons)))
    self.node_id.extend(ids)
    self.node_lat.extend(lats)
    self.node_lon.extend(lons)
    self.way_node.append(len(self.node_id))
    for k, v in tags:
      self.tag.append(self.string(k))
      self.tag.append(self.string(v))
    self.way_tag.append(len(self.tag) // 2)
    for cell in cells:
      self.cells.setdefault(cell, array("I")).append(w)

  def write(self, path, date):
    str_at = array("I", [0])
    blob = bytearray()
    for text in self.strings:  # in the order numbered
      blob += text.encode()
      str_at.append(len(blob))
    cell_at = array("I", [0])
    cell_way = array("I")
    for c in range(CELLS * CELLS):
      cell_way.extend(self.cells.get(c, ()))
      cell_at.append(len(cell_way))
    parts = [("way_id", self.way_id), ("way_box", self.way_box), ("way_node", self.way_node),
             ("way_tag", self.way_tag), ("node_id", self.node_id), ("node_lat", self.node_lat),
             ("node_lon", self.node_lon), ("tag", self.tag), ("str_at", str_at), ("str", array("B", bytes(blob))),
             ("cell_at", cell_at), ("cell_way", cell_way)]
    header = {"south": self.row, "west": self.column, "degrees": 1, "cells": CELLS, "date": date,
              "ways": len(self.way_id), "arrays": {}}
    # the header's own length moves the arrays: room for the offsets is kept by padding it
    at = 4096
    for name, data in parts:
      header["arrays"][name] = [at, len(data), data.typecode]
      at += -(-len(data) * data.itemsize // 8) * 8
    text = json.dumps(header).encode()
    assert len(MAGIC) + 4 + len(text) <= 4096
    with open(path + ".tmp", "wb") as f:
      f.write(MAGIC + struct.pack("<I", len(text)) + text)
      for name, data in parts:
        f.seek(header["arrays"][name][0])
        if sys.byteorder != "little":
          data = array(data.typecode, data)
          data.byteswap()
        data.tofile(f)
      f.truncate(at)
    os.replace(path + ".tmp", path)
    return at


def main(out, date):
  os.makedirs(out, exist_ok=True)
  files = {}
  ways = 0
  for line in sys.stdin:
    if not line.startswith("w"):
      continue
    fields = line.split(" ")
    tags_text = next((f[1:] for f in fields if f.startswith("T")), "")
    nodes_text = next((f[1:] for f in fields if f.startswith("N")), "").strip()
    tags = []
    highway = None
    for pair in tags_text.split(","):
      k, _, v = pair.partition("=")
      k, v = unescape(k), unescape(v)
      if k == "highway":
        highway = v
      if k in KEEP_TAGS or k.startswith(KEEP_PREFIX):
        tags.append((k, v))
    if highway is None or highway in SKIP_HIGHWAY or not nodes_text:
      continue
    ids, lats, lons = [], [], []
    for nd in nodes_text.split(","):
      ref, _, pos = nd[1:].partition("x")
      lon, _, lat = pos.partition("y")
      if not lat:  # a node outside the extract has no position
        continue
      ids.append(int(ref))
      lats.append(to_units(lat))
      lons.append(to_units(lon))
    if len(ids) < 2:
      continue
    by_file = {}
    for row, column in cells_of(lats, lons):
      key = (row // CELLS, column // CELLS)
      by_file.setdefault(key, []).append((row % CELLS) * CELLS + column % CELLS)
    for key, cells in by_file.items():
      if key not in files:
        files[key] = MapFile(*key)
      files[key].add(int(fields[0][1:]), tags, ids, lats, lons, cells)
    ways += 1
    if ways % 200000 == 0:
      print(f"{ways} ways, {len(files)} files", file=sys.stderr)

  index = {}
  for (row, column), mf in sorted(files.items()):
    name = f"{row:+03d}_{column:+04d}.dpmap"
    size = mf.write(os.path.join(out, name), date)
    index[name] = {"south": row, "west": column, "ways": len(mf.way_id), "bytes": size}
  with open(os.path.join(out, "index.json"), "w") as f:
    json.dump({"date": date, "files": index}, f, indent=1)
  print(f"{ways} ways in {len(files)} files, {sum(v['bytes'] for v in index.values()) / 1e6:.1f} MB", file=sys.stderr)


if __name__ == "__main__":
  main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
