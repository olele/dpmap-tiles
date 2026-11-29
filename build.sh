#!/bin/bash
# Builds the archives of every country in regions.json into dist/. Needs osmium-tool, python3, curl.
set -euo pipefail
cd "$(dirname "$0")"
FILTER="w/highway!=footway,path,corridor,bridleway,steps,cycleway,construction,bus_guideway,escape,service,track"
rm -rf work dist && mkdir -p work dist
python3 -c "import json; [print(c['id'], c['source']) for c in json.load(open('regions.json'))['countries']]" |
while read -r id source; do
  if [ -n "${LOCAL_PBF:-}" ]; then
    cp "$LOCAL_PBF" work/$id.osm.pbf
  else
    curl -fSL --retry 3 -o work/$id.osm.pbf "$source"
    curl -fsSL --retry 3 "$source.md5" | awk '{print $1}' > work/$id.md5
    [ "$(md5sum work/$id.osm.pbf | awk '{print $1}')" = "$(cat work/$id.md5)" ]
  fi
  date=$(osmium fileinfo -g header.option.osmosis_replication_timestamp work/$id.osm.pbf | cut -c1-10)
  osmium tags-filter work/$id.osm.pbf "$FILTER" -o work/$id.roads.osm.pbf -O
  osmium add-locations-to-ways work/$id.roads.osm.pbf -f opl -o - | python3 make_tiles.py work/$id "${date:-$(date -u +%F)}"
  python3 pack.py $id work/$id dist
  rm -rf work/$id work/$id.osm.pbf work/$id.roads.osm.pbf
done
ls -la dist
