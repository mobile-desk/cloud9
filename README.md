# Operator Profiler

A VALORANT pre-match scouting tool for coaches: how often an opponent has an
Operator, who holds it, where they set up and how early. Built for Category 1 of
the Cloud9 x JetBrains Sky's The Limit Hackathon 2026.

**Status:** early version. Parsed round and Operator kill totals match the raw
files for 49 real Game Changers series (118 maps). The handling of abandoned maps
is still marked `ASSUMED` in `opprofiler/grid.py`.

## Run

Needs Python 3.11 or later.

```
python -m opprofiler --sample
python -m http.server 8000 --directory web
```

Then open http://localhost:8000.

## Real data

Get the data from the
[hackathon starter repository](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter)
and read its license first. Never commit the data or `web/data.json` here.

```
pip install -e .
python -m opprofiler --input path/to/stl-hackathon-2026-grid-starter/val --limit 5
```

## Map areas

Maps are drawn from play: the outline is where players walked, sites are clusters
of plant positions and spawns are where teams stood as freeze time ended. No game
art is used. Sites are numbered west to east. To use your own names, add them to
`site_names.json` and rebuild:

```
{ "haven": { "1": "C site", "2": "B site", "3": "A site" } }
```

The letters above only show the format. Check them against the game.

## Tests

```
python -m unittest
```

## How the numbers are counted

- A player counts as a holder if they are alive with an Operator after freeze
  time ends, including one picked up during the round.
- "Operator kills" are kills the feed credits to the Operator.
- One position per holder per time window per round: the last one seen in that window.
- Loadout value is the team's total at the end of freeze time.

## License

The source code is MIT licensed (see `LICENSE`). The license does not cover GRID esports data, which is not included in this repository and has its own terms.
