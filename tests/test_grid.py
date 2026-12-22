import json
import tempfile
import unittest
from pathlib import Path

from opprofiler.grid import parse_series
from opprofiler.maps import find_sites
from opprofiler.synth import write_series


def envelope(second, kind, **extra):
    return {
        "seriesId": "s",
        "occurredAt": f"2026-01-01T00:00:{second:02d}.000Z",
        "events": [{"type": kind, **extra}],
    }


def state(alive=True):
    player = {
        "id": "p",
        "name": "Holder",
        "alive": alive,
        "inventory": {"items": [{"name": "Operator", "quantity": 1}]},
        "position": {"x": 10, "y": 20},
    }
    team = {"id": "t", "name": "Team", "side": "defender", "loadoutValue": 500, "players": [player]}
    return {"games": [{"id": "g", "map": {"name": "m"}, "teams": [team]}]}


def full(kind, second=0, **kwargs):
    return envelope(second, kind, seriesState=state(**kwargs), includesFullState=True)


def kill(weapon):
    delta = {"round": {"weaponKills": {weapon: 1}}}
    return envelope(5, "player-killed-player", actor={"id": "p", "stateDelta": delta})


def parse(envelopes):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "events_s_grid.jsonl"
        path.write_text("\n".join(map(json.dumps, envelopes)), encoding="utf-8")
        return parse_series(path)


class ParseSeries(unittest.TestCase):
    def test_records_holder_position_and_kills(self):
        (record,) = parse(
            [
                full("game-started-round"),
                envelope(1, "round-ended-freezetime"),
                kill("operator"),
                kill("classic"),
                envelope(9, "team-won-round"),
            ]
        )
        self.assertEqual((record["map"], record["side"], record["loadout"]), ("m", "defender", 500))
        (holder,) = record["holders"]
        self.assertEqual(holder["kills"], 1)
        self.assertEqual(holder["positions"], [{"bucket": "0-20s", "x": 10, "y": 20}])

    def test_dead_player_is_not_a_holder(self):
        (record,) = parse(
            [
                full("game-started-round", alive=False),
                envelope(1, "round-ended-freezetime"),
                envelope(9, "team-won-round"),
            ]
        )
        self.assertEqual(record["holders"], [])

    def test_dropping_the_weapon_ends_possession(self):
        drop = envelope(2, "player-dropped-item", actor={"id": "p"}, target={"state": {"name": "Operator"}})
        pick = envelope(3, "player-pickedUp-item", actor={"id": "p"}, target={"state": {"name": "Operator"}})
        start = [full("game-started-round"), drop]
        end = [envelope(4, "round-ended-freezetime"), envelope(9, "team-won-round")]
        self.assertEqual(parse(start + end)[0]["holders"], [])
        self.assertEqual(len(parse(start + [pick] + end)[0]["holders"]), 1)

    def test_rolled_back_game_is_dropped(self):
        records = parse(
            [
                full("game-started-round"),
                envelope(1, "round-ended-freezetime"),
                envelope(9, "team-won-round"),
                envelope(10, "series-!started-game", target={"id": "g"}),
            ]
        )
        self.assertEqual(records, [])

    def test_rewound_round_is_counted_once(self):
        played = [
            full("game-started-round"),
            envelope(1, "round-ended-freezetime"),
            envelope(9, "team-won-round"),
        ]
        rewind = envelope(10, "game-!started-round", target={"id": "round-1"})
        (record,) = parse(played + [rewind] + played)
        self.assertEqual(record["round"], 1)

    def test_plants_group_into_sites_and_strays_are_ignored(self):
        plants = [(0, 0), (100, 0), (8000, 0), (8100, 0)] * 10 + [(4000, 9000)]
        self.assertEqual(find_sites(plants), [(50.0, 0.0, 20), (8050.0, 0.0, 20)])

    def test_sample_series_has_two_records_per_round(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_series(Path(folder) / "events_1_grid.jsonl", rounds=24)
            records = parse_series(path)
        self.assertEqual(len(records), 48)
        pistols = [r for r in records if r["round"] in (1, 13)]
        self.assertTrue(all(not r["holders"] for r in pistols))


if __name__ == "__main__":
    unittest.main()
