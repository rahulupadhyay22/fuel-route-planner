"""Turn a start and a finish into a fuel plan. The only module that calls external APIs."""

import re

import requests
from django.conf import settings
from django.core.cache import cache

from .data import city_key, places, stations
from .errors import PlannerError
from .geo import stations_near, thin_route
from .optimizer import NoFuelPlan, plan_stops

METERS_PER_MILE = 1609.344

http = requests.Session()  # keeps connections open between requests
http.headers["User-Agent"] = "fuel-route-planner/1.0"


def get_json(url, params, service):
    try:
        response = http.get(url, params=params, timeout=settings.HTTP_TIMEOUT)
        # OSRM reports "no route" as a 400 with a JSON body, so 400 is left to the caller.
        if response.status_code != 400:
            response.raise_for_status()
        return response.json()
    except requests.Timeout as exc:
        raise PlannerError(f"The {service} service timed out. Try again.", 504) from exc
    except requests.RequestException as exc:
        raise PlannerError(f"The {service} service is unavailable. Try again.", 502) from exc


def find_local(text):
    """Look up a ZIP code or 'City, State' without a network call."""
    cities, zips, states = places()
    text = re.sub(r",?\s*(usa|us|united states)\.?$", "", text.strip(), flags=re.I)
    if match := re.fullmatch(r"(\d{5})(-\d{4})?", text):
        return zips.get(match[1])
    city, comma, state = text.rpartition(",")
    if not comma:
        return None
    return cities.get((city_key(city), states.get(state.strip().lower())))


def geocode(text):
    """Return ((lat, lon), external calls made)."""
    if point := find_local(text):
        return point, 0
    key = "geocode:" + " ".join(text.lower().split()).encode().hex()
    point, calls = cache.get(key), 0
    if point is None:
        params = {"q": text, "format": "jsonv2", "limit": 1, "addressdetails": 1}
        results = get_json(f"{settings.NOMINATIM_URL}/search", params, "geocoding")
        if not isinstance(results, list) or not results:
            raise PlannerError(f"Could not find '{text}'. Try 'City, State' or a ZIP code.", 400)
        if results[0].get("address", {}).get("country_code") != "us":
            raise PlannerError(
                f"'{text}' was not found in the USA. Try 'City, State' or a ZIP code.", 400
            )
        point, calls = (float(results[0]["lat"]), float(results[0]["lon"])), 1
        cache.set(key, point, settings.CACHE_SECONDS)
    return point, calls


def fetch_route(start, finish):
    """One OSRM call. Returns (points as [(lat, lon)], miles, hours)."""
    coordinates = f"{start[1]:.6f},{start[0]:.6f};{finish[1]:.6f},{finish[0]:.6f}"
    data = get_json(
        f"{settings.OSRM_URL}/route/v1/driving/{coordinates}",
        {"overview": "full", "geometries": "geojson"},
        "routing",
    )
    if data.get("code") == "NoRoute":
        raise PlannerError("There is no driving route between these locations.", 422)
    if data.get("code") != "Ok":
        raise PlannerError("The routing service could not process this request.", 502)
    route = data["routes"][0]
    points = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
    return points, route["distance"] / METERS_PER_MILE, route["duration"] / 3600


def build_plan(start, finish):
    points, distance, hours = fetch_route(start, finish)
    if distance < 0.1:
        raise PlannerError("Start and finish are the same place.", 400)
    route = thin_route(points, distance)

    for corridor in settings.CORRIDOR_MILES:
        nearby = stations_near(route, stations(), corridor)
        try:
            chosen = plan_stops(
                [(mile, station.price) for mile, station, _ in nearby],
                distance,
                settings.MAX_RANGE_MILES,
                settings.MILES_PER_GALLON,
                settings.MIN_SAVING_PER_STOP,
            )
            break
        except NoFuelPlan as exc:
            problem = exc
    else:
        raise PlannerError(f"This trip cannot be fuelled: {problem}", 422)

    stops = []
    for index, gallons in chosen:
        mile, station, off_route = nearby[index]
        stops.append({
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "latitude": station.lat,
            "longitude": station.lon,
            "route_mile": round(mile, 1),
            "miles_off_route": round(off_route, 1),
            "price_per_gallon": round(station.price, 3),
            "gallons": round(gallons, 2),
            "cost": round(gallons * station.price, 2),
        })
    return {
        "distance_miles": round(distance, 1),
        "duration_hours": round(hours, 1),
        "total_gallons": round(distance / settings.MILES_PER_GALLON, 2),
        "total_fuel_cost": round(sum(stop["cost"] for stop in stops), 2),
        "fuel_stops": stops,
        "route": {
            "type": "LineString",
            "coordinates": [[round(lon, 5), round(lat, 5)] for lat, lon, _ in route],
        },
    }


def plan_trip(start_text, finish_text):
    start, start_calls = geocode(start_text)
    finish, finish_calls = geocode(finish_text)
    key = "plan:{:.5f},{:.5f};{:.5f},{:.5f}".format(*start, *finish)
    plan = cache.get(key)
    cached = plan is not None
    if not cached:
        plan = build_plan(start, finish)
        cache.set(key, plan, settings.CACHE_SECONDS)
    return {
        "start": {"query": start_text, "latitude": start[0], "longitude": start[1]},
        "finish": {"query": finish_text, "latitude": finish[0], "longitude": finish[1]},
        "vehicle": {
            "max_range_miles": settings.MAX_RANGE_MILES,
            "miles_per_gallon": settings.MILES_PER_GALLON,
        },
        "external_api_calls": start_calls + finish_calls + (not cached),
        "cached": cached,
        **plan,
    }
