"""Distances, and matching stations to a route."""

from collections import defaultdict
from math import asin, ceil, cos, floor, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE = 69.0
CELL = 0.25  # grid cell size in degrees


def miles_between(a, b):
    lat1, lat2 = radians(a[0]), radians(b[0])
    h = (
        sin((lat1 - lat2) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(radians(a[1] - b[1]) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def thin_route(points, distance):
    """Reduce a route to [(lat, lon, mile)] about every mile (closer on short trips).

    Miles are scaled so that the last point is exactly at the routed distance.
    """
    step = min(1.0, distance / 500)
    thinned, travelled, previous = [(*points[0], 0.0)], 0.0, points[0]
    for point in points[1:]:
        travelled += miles_between(previous, point)
        previous = point
        if travelled - thinned[-1][2] >= step:
            thinned.append((*point, travelled))
    if thinned[-1][2] < travelled:
        thinned.append((*previous, travelled))
    scale = distance / travelled if travelled else 1
    return [(lat, lon, mile * scale) for lat, lon, mile in thinned]


def stations_near(route, stations, corridor):
    """Return [(route_mile, station, miles_off_route)] within `corridor` miles, by mile."""
    grid = defaultdict(list)
    for point in route:
        grid[floor(point[0] / CELL), floor(point[1] / CELL)].append(point)

    # Many stations share a city, so match each location only once.
    by_location = defaultdict(list)
    for station in stations:
        by_location[station.lat, station.lon].append(station)

    reach_lat = ceil(corridor / (MILES_PER_DEGREE * CELL))
    found = []
    for location, group in by_location.items():
        row, col = floor(location[0] / CELL), floor(location[1] / CELL)
        reach_lon = ceil(corridor / (MILES_PER_DEGREE * CELL * cos(radians(location[0]))))
        nearby = (
            (miles_between(location, point), point[2])
            for r in range(row - reach_lat, row + reach_lat + 1)
            for c in range(col - reach_lon, col + reach_lon + 1)
            for point in grid.get((r, c), ())
        )
        off_route, mile = min(nearby, default=(None, None))
        if off_route is not None and off_route <= corridor:
            found.extend((mile, station, off_route) for station in group)
    return sorted(found, key=lambda item: (item[0], item[1].price))
