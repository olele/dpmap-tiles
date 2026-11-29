# dpmap-tiles

Road maps for an offline driving assistant, cut from [OpenStreetMap](https://www.openstreetmap.org) into one small
file per square degree and packed by region. A weekly job rebuilds them and publishes them as the `maps` release:

    https://github.com/olele/dpmap-tiles/releases/download/maps/catalog.json
    https://github.com/olele/dpmap-tiles/releases/download/maps/<region>.tar.gz

`catalog.json` lists countries and regions with the archive of each, its size, sha256 and the `.dpmap` files inside.
The file format is described at the top of `make_tiles.py`. Regions are boxes in `regions.json`; to add a country,
add its Geofabrik extract and boxes there.

Build locally: `./build.sh` (osmium-tool, python3, curl).

Map data © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/). Extracts from
[Geofabrik](https://download.geofabrik.de).
