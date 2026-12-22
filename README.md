# Fuel Route Planner API

Give it a start and a finish in the USA. It returns the driving route, the most cost-effective
places to refuel, and the total fuel cost, for a vehicle with a 500-mile range that does 10 mpg.

Built with Django 6.1. No API keys and no database are needed.

## Run it

Requires Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

- API: <http://127.0.0.1:8000/api/route/?start=New+York,+NY&finish=Los+Angeles,+CA>
- Map: <http://127.0.0.1:8000/>
- Tests: `python manage.py test`
- Postman: import `postman_collection.json`

## API

`GET /api/route/?start=<place>&finish=<place>`

A place is `City, State`, a ZIP code or a street address.

```json
{
  "map_url": "http://127.0.0.1:8000/?start=...&finish=...",
  "external_api_calls": 1,
  "cached": false,
  "distance_miles": 2796.8,
  "total_gallons": 279.68,
  "total_fuel_cost": 850.89,
  "fuel_stops": [
    {"name": "...", "city": "Palisades Park", "state": "NJ", "route_mile": 6.4,
     "price_per_gallon": 3.099, "gallons": 6.61, "cost": 20.48}
  ],
  "route": {"type": "LineString", "coordinates": [[-74.0, 40.7]]}
}
```

The example is shortened. `route` is GeoJSON, and `map_url` opens the same trip on an interactive map.

| Status | Meaning |
|---|---|
| 400 | Missing input, unknown place, or a place outside the USA |
| 422 | No driving route, or no fuel station within range |
| 502 / 504 | The routing or geocoding service failed or timed out |

## How it works

1. **Locate** (`services.py`, `data.py`): cities and ZIP codes are looked up in memory. Only a
   street address or an unrecognised place needs a call to Nominatim.
2. **Route** (`services.py`): one call to OSRM.
3. **Match** (`geo.py`): a grid index finds the stations within 10 miles of the route. The search
   widens to 25 and then 50 miles only if no plan is possible.
4. **Optimise** (`optimizer.py`): at each station, if somewhere at least as cheap is in range, buy
   just enough to reach it. Otherwise fill up and go to the cheapest station in range. The tests
   compare this with an exhaustive search on 500 random cases.

| | External calls |
|---|---|
| City or ZIP code | 1 |
| Each street address | +1 (3 at most) |
| Repeated trip, or opening its map | 0 |

New York to Los Angeles took about 1.4 s on the first request, nearly all of it waiting for OSRM,
and under 10 ms when repeated.

## Assumptions

- **All fuel burned is paid for.** The brief gives no starting fuel level, so fuel used before the
  first stop is bought at that stop. Total gallons always equal distance / 10.
- **Fewer stops beat tiny savings.** A stop is dropped if it saves $3 or less
  (`MIN_SAVING_PER_STOP`). From New York to Los Angeles this gives 9 stops instead of 18 for $2.77 more.
- **Duplicate prices.** The CSV lists some stations several times at different prices, with no
  date. The lowest is used.
- **Station positions are approximate.** The CSV has no coordinates, so stations are placed at the
  centre of their city. The detour to a station is reported (`miles_off_route`) but not costed.
- **USA only.** Start and finish must be in the USA, and Canadian stations in the CSV are ignored. The
  fastest route may still pass through Canada (Detroit to Buffalo, for example).

## Limits

- The public OSRM and Nominatim servers are for light use. Set `OSRM_URL` and `NOMINATIM_URL` to
  use your own.
- The cache is per process. Use Redis if you run several workers.
- For production set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

## Credits

Routing by [OSRM](https://project-osrm.org). Map data © OpenStreetMap contributors. Postal codes from
[GeoNames](https://www.geonames.org), CC BY 4.0.
