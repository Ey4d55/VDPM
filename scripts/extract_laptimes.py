"""Extract qualifying lap times from the TUMFTM f1-timing-database (CC BY-NC-SA 3.0).

Usage::

    python scripts/extract_laptimes.py /path/to/F1_timingdata_2014_2019.sqlite \
        data/laptimes/qualifying_2014_2019.csv

For every race the script records the fastest lap set by any driver in any
qualifying session (Q1, Q2 or Q3) and the best lap of the driver who
qualified first. Location names are mapped to the track names of the TUM
racetrack database.
"""

from __future__ import annotations

import csv
import sqlite3
import sys

TRACK = {"KualaLumpur": "Sepang"}  # every other location name is identical


def main(db: str, out: str) -> None:
    con = sqlite3.connect(db)
    rows = []
    for race_id, season, location, date in con.execute(
        "select id, season, location, date from races order by date"
    ):
        q = con.execute(
            "select position, q1laptime, q2laptime, q3laptime from qualifyings where race_id = ?",
            (race_id,),
        ).fetchall()
        laps = [t for r in q for t in r[1:] if t is not None and t > 0]
        pole = [t for r in q if r[0] == 1 for t in r[1:] if t is not None and t > 0]
        if not laps:
            continue
        rows.append(
            {
                "season": season,
                "date": date,
                "location": location,
                "track": TRACK.get(location, location),
                "fastest_qualifying_lap_s": f"{min(laps):.3f}",
                "pole_sitter_best_lap_s": f"{min(pole):.3f}" if pole else "",
            }
        )
    with open(out, "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} races written to {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
