"""Where to refuel, and how much to buy, for the lowest total cost.

Every gallon burned is paid for: the tank is empty at mile 0 and the first purchase is made
near the start, so the gallons bought always equal distance / mpg.
"""

START_WINDOW_MILES = 25


class NoFuelPlan(Exception):
    pass


def cheapest_purchases(stations, distance, max_range):
    """Exact optimum for `stations` = [(mile, price)] sorted by mile, the first at the start.

    Returns [(index, miles_of_fuel_bought)]. At each station:
      * if somewhere at least as cheap is in range, buy just enough to reach the first one
        (the destination counts as free);
      * otherwise fill up and go to the cheapest station in range.
    """
    nodes = [*stations, (distance, 0.0)]
    here, fuel, purchases = 0, 0.0, []
    while here < len(nodes) - 1:
        mile, price = nodes[here]
        cheapest = target = None
        for j in range(here + 1, len(nodes)):
            if nodes[j][0] - mile > max_range:
                break
            if nodes[j][1] <= price:
                target = j
                break
            if cheapest is None or nodes[j][1] < nodes[cheapest][1]:
                cheapest = j
        if target is None and cheapest is None:
            raise NoFuelPlan(f"No fuel station within {max_range} miles after mile {mile:.0f}.")
        if target is not None:
            bought = max(0.0, nodes[target][0] - mile - fuel)
        else:
            target, bought = cheapest, max_range - fuel
        if bought > 0:
            purchases.append((here, bought))
        fuel += bought - (nodes[target][0] - mile)
        here = target
    return purchases


def plan_stops(stations, distance, max_range, mpg, min_saving):
    """Choose stops from `stations` = [(mile, price)] sorted by mile.

    Returns [(index, gallons)]. Stops that save no more than `min_saving` dollars are dropped.
    """
    window = START_WINDOW_MILES
    while not (nearby := [i for i, s in enumerate(stations) if s[0] <= window]):
        if window >= max_range:
            raise NoFuelPlan("No fuel station near the start of the route.")
        window *= 2
    first = min(nearby, key=lambda i: stations[i][1])

    def solve(indexes):
        # The first stop supplies the fuel used since the start, so it is placed at mile 0.
        subset = [(0.0, stations[indexes[0]][1]), *(stations[i] for i in indexes[1:])]
        bought = cheapest_purchases(subset, distance, max_range)
        cost = sum(miles / mpg * subset[k][1] for k, miles in bought)
        return cost, [(indexes[k], miles / mpg) for k, miles in bought]

    cost, stops = solve([first, *range(first + 1, len(stations))])
    while len(stops) > 1:
        options = []
        for skipped in range(1, len(stops)):
            try:
                options.append(solve([i for n, (i, _) in enumerate(stops) if n != skipped]))
            except NoFuelPlan:
                pass
        best = min(options, default=None, key=lambda option: option[0])
        if best is None or best[0] - cost > min_saving:
            break
        cost, stops = best
    return stops
