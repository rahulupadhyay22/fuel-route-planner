import random
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

from .data import places, stations
from .geo import miles_between, stations_near, thin_route
from .optimizer import NoFuelPlan, cheapest_purchases, plan_stops
from .services import find_local


def exhaustive_cost(stations, distance, max_range):
    """Independent optimum: try every whole-mile fuel level at every station."""
    nodes = [*stations, (distance, 0)]
    costs = {0: 0}  # fuel on arrival -> lowest cost so far
    for (mile, price), (next_mile, _) in zip(nodes, nodes[1:]):
        gap, following = next_mile - mile, {}
        for fuel, cost in costs.items():
            for level in range(max(fuel, gap), max_range + 1):
                total = cost + (level - fuel) * price
                if total < following.get(level - gap, float("inf")):
                    following[level - gap] = total
        costs = following
    return min(costs.values(), default=None)


class OptimizerTests(SimpleTestCase):
    def test_matches_exhaustive_search(self):
        rng, solved, impossible = random.Random(1), 0, 0
        for _ in range(500):
            distance, max_range = rng.randint(5, 40), rng.randint(5, 15)
            miles = sorted(rng.sample(range(1, distance), rng.randint(0, min(8, distance - 1))))
            options = [(mile, rng.randint(1, 9)) for mile in [0, *miles]]
            expected = exhaustive_cost(options, distance, max_range)
            if expected is None:
                impossible += 1
                with self.assertRaises(NoFuelPlan):
                    cheapest_purchases(options, distance, max_range)
                continue
            solved += 1
            bought = cheapest_purchases(options, distance, max_range)
            self.assertAlmostEqual(sum(m * options[i][1] for i, m in bought), expected)
            self.assertAlmostEqual(sum(m for _, m in bought), distance)
        self.assertGreater(min(solved, impossible), 50)

    def test_stop_with_negligible_saving_is_dropped(self):
        options = [(0, 3.00), (100, 2.99), (300, 2.50)]
        self.assertEqual([i for i, _ in plan_stops(options, 600, 500, 10, 3.0)], [0, 2])
        self.assertEqual([i for i, _ in plan_stops(options, 600, 500, 10, 0.0)], [0, 1, 2])

    def test_gap_longer_than_range(self):
        with self.assertRaises(NoFuelPlan):
            plan_stops([(0, 3.0), (501, 3.0)], 900, 500, 10, 3.0)


class DataTests(SimpleTestCase):
    def test_stations_are_unique_us_and_lowest_price(self):
        by_id = {s.id: s for s in stations()}
        self.assertEqual(len(by_id), len(stations()))
        self.assertGreater(len(by_id), 6000)
        self.assertFalse({"ON", "AB", "BC", "QC"} & {s.state for s in stations()})
        self.assertEqual(by_id[5537].price, 3.359)  # listed five times

    def test_local_lookup(self):
        new_york = find_local("New York, NY")
        self.assertLess(miles_between(new_york, (40.75, -73.98)), 10)
        for text in ("new york, new york", "New York, NY, USA"):
            self.assertEqual(find_local(text), new_york)
        self.assertEqual(find_local("St. Louis, MO"), find_local("Saint Louis, Missouri"))
        self.assertEqual(find_local("10001"), places()[1]["10001"])
        for text in ("Chicago", "Toronto, ON", "00000", "1 Main St, Chicago, IL"):
            self.assertIsNone(find_local(text))


class GeoTests(SimpleTestCase):
    def test_only_stations_in_corridor_with_route_mile(self):
        route = thin_route([(40.0, -100 + i / 100) for i in range(500)], 300)
        self.assertAlmostEqual(route[-1][2], 300)
        near = Mock(lat=40.1, lon=-97.5, price=3)
        far = Mock(lat=40.5, lon=-97.5, price=3)
        [(mile, station, off_route)] = stations_near(route, [near, far], 10)
        self.assertIs(station, near)
        self.assertAlmostEqual(mile, 150, delta=2)
        self.assertAlmostEqual(off_route, 6.9, delta=0.2)
        self.assertEqual(len(stations_near(route, [near, far], 50)), 2)


def reply(body, status=200):
    response = requests.Response()
    response.status_code = status
    response.json = lambda: body
    return response


def osrm_reply():
    """A straight line from Dallas to Atlanta."""
    line = [[-96.8 + 12.4 * i / 1000, 32.8 + 0.95 * i / 1000] for i in range(1001)]
    route = {"distance": 780 * 1609.344, "duration": 43200, "geometry": {"coordinates": line}}
    return reply({"code": "Ok", "routes": [route]})


@patch("planner.services.http.get")
class ApiTests(SimpleTestCase):
    trip = {"start": "Dallas, TX", "finish": "Atlanta, GA"}

    def setUp(self):
        cache.clear()

    def get(self, **params):
        return self.client.get("/api/route/", params or self.trip)

    def test_plan_uses_one_call_then_the_cache(self, http_get):
        http_get.return_value = osrm_reply()
        body = self.get().json()
        self.assertEqual((http_get.call_count, body["external_api_calls"]), (1, 1))
        stops = body["fuel_stops"]
        self.assertGreaterEqual(len(stops), 2)
        self.assertEqual(body["total_gallons"], 78)
        self.assertAlmostEqual(sum(s["gallons"] for s in stops), 78, delta=0.05)
        self.assertAlmostEqual(sum(s["cost"] for s in stops), body["total_fuel_cost"], places=2)
        miles = [0, *(s["route_mile"] for s in stops[1:]), 780]
        self.assertLessEqual(max(b - a for a, b in zip(miles, miles[1:])), 500)
        self.assertIn("start=Dallas%2C+TX", body["map_url"])

        again = self.get().json()
        self.assertEqual((http_get.call_count, again["external_api_calls"]), (1, 0))
        self.assertTrue(again["cached"])
        self.assertEqual(again["fuel_stops"], stops)

    def test_address_outside_usa_is_rejected(self, http_get):
        http_get.return_value = reply([{"lat": "43", "lon": "-79", "address": {"country_code": "ca"}}])
        response = self.get(start="Toronto, ON", finish="Atlanta, GA")
        self.assertEqual(response.status_code, 400)
        self.assertIn("USA", response.json()["error"])

    def test_missing_input(self, http_get):
        response = self.get(start="Dallas, TX")
        self.assertEqual(response.status_code, 400)
        self.assertIn("finish", response.json()["fields"])
        http_get.assert_not_called()

    def test_upstream_failures(self, http_get):
        for outcome, status in (
            (requests.Timeout(), 504),
            (requests.ConnectionError(), 502),
            (reply({}, 500), 502),
            (reply({"code": "NoRoute"}, 400), 422),
        ):
            with self.subTest(status=status):
                http_get.side_effect = [outcome]
                self.assertEqual(self.get().status_code, status)

    def test_map_page(self, http_get):
        response = self.client.get("/", self.trip)
        self.assertContains(response, "/api/route/")
        self.assertEqual(response["Referrer-Policy"], "strict-origin-when-cross-origin")
        http_get.assert_not_called()
