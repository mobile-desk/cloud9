"""Replay a GRID VALORANT series file into one record per team per round.

All knowledge of the feed layout lives in this module. Events carry either the
full series state or only the parts that changed. Positions, health and money
arrive as changes; inventories are read from full states and pickup/drop events.
"""

import io
import json
from datetime import datetime
from pathlib import Path

from .maps import MapStats

WEAPON = "operator"  # compared without case
# Seconds after freeze time ends. Each holder gives one position per bucket.
BUCKETS = (("0-20s", 0, 20), ("20-40s", 20, 40), ("40s+", 40, float("inf")))


def read_envelopes(path):
    path = Path(path)
    if path.suffix == ".zst":
        import zstandard  # only needed for compressed files

        with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as stream:
            yield from map(json.loads, io.TextIOWrapper(stream, encoding="utf-8"))
    else:
        with path.open(encoding="utf-8") as lines:
            yield from map(json.loads, lines)


def _is_weapon(name):
    return str(name).lower() == WEAPON


def _carries(inventory):
    return any(
        _is_weapon(item.get("name")) and item.get("quantity", 1) > 0
        for item in inventory.get("items", [])
    )


def _time(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


class _Replay:
    def __init__(self, series_id, maps):
        self.series_id = series_id
        self.maps = maps
        self.records = []
        self.players = {}  # player id -> latest known state
        self.teams = {}  # team id -> latest known state (without players)
        self.game_id = None
        self.map = None
        self.bounds = None
        self.number = 0
        self.live = None  # set between freeze end and round end

    def merge_series_state(self, state, full):
        games = (state or {}).get("games")
        if not games:
            return
        game = games[-1]
        self.game_id = game.get("id", self.game_id)
        arena = game.get("map") or {}
        self.map = arena.get("name", self.map)
        self.bounds = arena.get("bounds", self.bounds)
        for team in game.get("teams", []):
            known = self.teams.setdefault(team["id"], {})
            known.update({k: v for k, v in team.items() if k != "players"})
            for player in team.get("players", []):
                latest = self.players.setdefault(player["id"], {"teamId": team["id"]})
                latest.update(player)
                if full and "inventory" in player:
                    latest["armed"] = _carries(player["inventory"])

    def holders(self):
        return [
            pid for pid, p in self.players.items() if p.get("armed") and p.get("alive", True)
        ]

    def start_round(self, at):
        # Taken at freeze end, before sides or money can change.
        teams = {tid: dict(team) for tid, team in self.teams.items()}
        self.live = {"start": at, "holders": {}, "teams": teams}
        # Players are still inside their spawn barriers at this moment.
        for player in self.players.values():
            side = teams.get(player.get("teamId"), {}).get("side")
            if side and player.get("position"):
                self.map_stats().spawn(side, player["position"])

    def map_stats(self):
        stats = self.maps.setdefault(self.map or "unknown", MapStats())
        stats.bounds = self.bounds or stats.bounds
        return stats

    def holder(self, pid):
        player = self.players[pid]
        return self.live["holders"].setdefault(
            pid,
            {
                "id": pid,
                "name": player.get("name", pid),
                "agent": (player.get("character") or {}).get("name", "unknown").title(),
                "team_id": player.get("teamId"),
                "positions": {},
                "kills": 0,
            },
        )

    def sample(self, at):
        seconds = (at - self.live["start"]).total_seconds()
        bucket = next((name for name, lo, hi in BUCKETS if lo <= seconds < hi), None)
        for pid in self.holders():
            entry = self.holder(pid)
            position = self.players[pid].get("position")
            if position and bucket:
                # Later samples replace earlier ones: where they ended up in this window.
                entry["positions"][bucket] = (round(position["x"]), round(position["y"]))

    def end_round(self):
        if not self.live:
            return
        for team_id, team in self.live["teams"].items():
            holders = [
                {**h, "positions": [{"bucket": b, "x": x, "y": y} for b, (x, y) in h["positions"].items()]}
                for h in self.live["holders"].values()
                if h["team_id"] == team_id
            ]
            self.records.append(
                {
                    "series_id": self.series_id,
                    "game_id": self.game_id,
                    "map": self.map or "unknown",
                    "bounds": self.bounds,
                    "round": self.number,
                    "team_id": team_id,
                    "team": team.get("name", team_id),
                    "side": team.get("side", "unknown"),
                    "loadout": team.get("loadoutValue"),
                    "holders": holders,
                }
            )
        self.live = None

    def handle(self, event, at):
        kind = event.get("type", "")
        actor = event.get("actor") or {}
        target = event.get("target") or {}
        if kind == "series-!started-game":
            # An abandoned map is rolled back. ASSUMED: target.id is the game id.
            self.records = [r for r in self.records if r["game_id"] != target.get("id")]
            self.live = None
            return
        if kind == "game-!started-round":
            # A round was rewound and will be replayed. target.id looks like "round-15".
            number = int(target["id"].rsplit("-", 1)[1])
            self.records = [
                r for r in self.records
                if r["game_id"] != self.game_id or r["round"] < number
            ]
            self.number, self.live = number - 1, None
            return
        if kind == "series-started-game":
            self.players, self.teams, self.number, self.live = {}, {}, 0, None

        self.merge_series_state(event.get("seriesState"), event.get("includesFullState"))
        if kind in ("player-pickedUp-item", "player-dropped-item"):
            if _is_weapon((target.get("state") or {}).get("name")) and actor.get("id") in self.players:
                self.players[actor["id"]]["armed"] = kind == "player-pickedUp-item"

        if kind == "game-started-round":
            self.number += 1
        elif kind == "round-ended-freezetime":
            self.start_round(at)
        if not self.live:
            return

        self.sample(at)
        stats = self.map_stats()
        for player in self.players.values():
            if player.get("position") and player.get("alive", True):
                stats.visit(player["position"])
        if kind == "player-completed-plantBomb":
            position = self.players.get(actor.get("id"), {}).get("position")
            if position:
                stats.plant(position)
        if kind == "player-killed-player" and actor.get("id") in self.players:
            weapons = ((actor.get("stateDelta") or {}).get("round") or {}).get("weaponKills") or {}
            kills = sum(count for name, count in weapons.items() if _is_weapon(name))
            if kills:
                self.holder(actor["id"])["kills"] += 1
        elif kind in ("team-won-round", "game-ended-round"):
            self.end_round()


def parse_series(path, maps=None):
    """Return the team-round records of one series file.

    If maps is given (map name -> MapStats), movement and plants are added to it.
    """
    maps = {} if maps is None else maps
    replay = None
    for envelope in read_envelopes(path):
        if replay is None:
            replay = _Replay(envelope.get("seriesId"), maps)
        at = _time(envelope["occurredAt"])
        for event in envelope.get("events", []):
            replay.handle(event, at)
    return replay.records if replay else []
