"""In-memory reference data: US places (GeoNames postal codes) and fuel stations (CSV)."""

import csv
import io
import re
import zipfile
from collections import defaultdict
from functools import lru_cache
from statistics import median
from typing import NamedTuple

from django.conf import settings


class Station(NamedTuple):
    id: int
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lon: float


def city_key(name):
    """Normalise a city name so 'St. Louis' == 'Saint Louis' and 'De Forest' == 'DeForest'."""
    name = re.sub(r"[^a-z0-9 ]", "", name.lower().replace("-", " "))
    for full, short in (("saint", "st"), ("mount", "mt"), ("fort", "ft")):
        name = re.sub(rf"\b{full}\b", short, name)
    return name.replace(" ", "")


@lru_cache(maxsize=1)
def places():
    """Return (cities, zips, states).

    cities: (city_key, 'TX') -> (lat, lon), the median of the city's ZIP code centroids
    zips:   '75001' -> (lat, lon)
    states: 'texas' -> 'TX' and 'tx' -> 'TX'
    """
    points, zips, states = defaultdict(list), {}, {}
    with zipfile.ZipFile(settings.POSTAL_ZIP) as archive, archive.open("US.txt") as raw:
        for line in io.TextIOWrapper(raw, "utf-8"):
            f = line.split("\t")
            zip_code, city, state_name, state = f[1:5]
            if not state:  # military mail (APO/FPO)
                continue
            point = float(f[9]), float(f[10])
            zips[zip_code] = point
            points[city_key(city), state].append(point)
            states[state_name.lower()] = states[state.lower()] = state
    cities = {
        key: (median(p[0] for p in pts), median(p[1] for p in pts)) for key, pts in points.items()
    }
    return cities, zips, states


@lru_cache(maxsize=1)
def stations():
    """US stations, one per OPIS ID, located at their city.

    The CSV repeats some IDs with different prices and no date; the lowest price is used.
    Canadian stations have no match in the US places and are left out.
    """
    cities = places()[0]
    best = {}
    with open(settings.FUEL_PRICES_CSV, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            city, state = row["City"].strip(), row["State"].strip()
            point = cities.get((city_key(city), state))
            if point is None:
                continue
            station_id, price = int(row["OPIS Truckstop ID"]), float(row["Retail Price"])
            if station_id not in best or price < best[station_id].price:
                best[station_id] = Station(
                    station_id, row["Truckstop Name"].strip(), row["Address"].strip(),
                    city, state, price, *point,
                )
    return list(best.values())
