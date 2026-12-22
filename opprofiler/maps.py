"""Draw each map from play itself: where players walked, planted and started.

No game art or map files are used.
"""

from collections import Counter
from math import dist

CELL = 200  # game units (cm) per outline square
MIN_VISITS = 2  # ignore squares touched once, such as mid-teleport positions
SITE_RADIUS = 2000  # plants closer than this belong to the same bomb site
MIN_PLANT_SHARE = 0.05


class MapStats:
    def __init__(self):
        self.bounds = None
        self.visits = Counter()
        self.plants = []
        self.spawns = {}  # side -> [x total, y total, count]

    def visit(self, position):
        self.visits[(int(position["x"] // CELL), int(position["y"] // CELL))] += 1

    def plant(self, position):
        self.plants.append((position["x"], position["y"]))

    def spawn(self, side, position):
        total = self.spawns.setdefault(side, [0, 0, 0])
        total[0] += position["x"]
        total[1] += position["y"]
        total[2] += 1


def find_sites(plants):
    """Group plant positions into sites, ordered west to east."""
    clusters = []
    for point in plants:
        near = [c for c in clusters if dist(point, _centre(c)) < SITE_RADIUS]
        if near:
            min(near, key=lambda c: dist(point, _centre(c))).append(point)
        else:
            clusters.append([point])
    kept = [c for c in clusters if len(c) >= max(1, MIN_PLANT_SHARE * len(plants))]
    return sorted((*_centre(c), len(c)) for c in kept)


def _centre(points):
    return tuple(sum(axis) / len(points) for axis in zip(*points))


def describe(stats, names):
    """Return the drawable description of one map.

    names maps a default site number ("1", "2", "3") to a coach's own label.
    """
    sites = [
        {"x": round(x), "y": round(y), "plants": count, "label": names.get(str(n), f"Site {n}")}
        for n, (x, y, count) in enumerate(find_sites(stats.plants), 1)
    ]
    spawns = [
        {"x": round(x / n), "y": round(y / n), "label": f"{side.title()} spawn"}
        for side, (x, y, n) in sorted(stats.spawns.items())
    ]
    cells = sorted(cell for cell, count in stats.visits.items() if count >= MIN_VISITS)
    return {"bounds": stats.bounds, "cell": CELL, "cells": cells, "sites": sites, "spawns": spawns}
