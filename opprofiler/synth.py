"""Write a made-up series file, shaped as grid.py expects, for tests and demos.

No real teams, players or match data are used.
"""

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

TEAMS = (("t1", "Sample Team A"), ("t2", "Sample Team B"))
AGENTS = ("Jett", "Chamber", "Sova", "Omen", "Killjoy")
# Favoured set-up spots per side, so the demo heatmap has visible clusters.
SPOTS = {"defender": [(1500, 4200), (-2600, 1800)], "attacker": [(300, -3100), (2400, -900)]}


def _players(team_id, holder, side, rng):
    players = []
    for index, agent in enumerate(AGENTS):
        pid = f"{team_id}-p{index}"
        x, y = rng.choice(SPOTS[side][:1] * 3 + SPOTS[side][1:])
        players.append(
            {
                "id": pid,
                "name": f"{team_id.upper()} Player {index + 1}",
                "character": {"name": agent},
                "alive": True,
                "inventory": {"items": [{"name": "Operator" if pid == holder else "Vandal", "quantity": 1}]},
                "position": {"x": x + rng.randint(-250, 250), "y": y + rng.randint(-250, 250)},
            }
        )
    return players


def write_series(path, series_id="sample-1", map_name="sample-map", rounds=24, seed=7):
    rng = random.Random(seed)
    clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
    lines = []

    def emit(kind, seconds, state=None, **extra):
        stamp = (clock + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")
        event = {"type": kind, **extra}
        if state:
            event["seriesState"] = state
            event["includesFullState"] = True
        lines.append(json.dumps({"seriesId": series_id, "occurredAt": stamp, "events": [event]}))

    emit("series-started-game", 0)
    for number in range(1, rounds + 1):
        clock += timedelta(seconds=150)
        sides = ("defender", "attacker") if number <= 12 else ("attacker", "defender")
        teams, holders = [], {}
        for (team_id, name), side in zip(TEAMS, sides):
            chance = 0.7 if side == "defender" else 0.35
            if number not in (1, 13) and rng.random() < chance:
                holders[team_id] = f"{team_id}-p{0 if rng.random() < 0.75 else 1}"
            teams.append(
                {
                    "id": team_id,
                    "name": name,
                    "side": side,
                    "loadoutValue": rng.randrange(4000, 26000, 100),
                    "players": _players(team_id, holders.get(team_id), side, rng),
                }
            )
        state = {"games": [{"id": f"{series_id}-g1", "map": {"name": map_name}, "teams": teams}]}
        emit("game-started-round", 0, state)
        emit("round-ended-freezetime", 30, state)
        for team_id, holder in holders.items():
            if rng.random() < 0.6:
                emit("player-killed-player", 45, actor={"type": "player", "id": holder, "stateDelta": {"round": {"weaponKills": {"operator": 1}}}})
        planter = f"{TEAMS[sides.index('attacker')][0]}-p4"
        emit("player-completed-plantBomb", 60, actor={"type": "player", "id": planter})
        emit("team-won-round", 90)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
