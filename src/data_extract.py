"""Export a DuckDB recording into a readable report and complete text dump.

Run with the project's Python environment: .venv/bin/python src/data_extract.py
An optional positional argument selects another database; --output-dir sets the
destination (by default, data/exports next to the selected database).
"""

import argparse
import csv
import json
from pathlib import Path

import duckdb


CHANNELS = [
    "Ground Speed", "Throttle Pos", "Brake Pos", "Steering Pos", "Engine RPM",
    "Lap Dist", "Total Dist", "G Force Lat", "G Force Long", "GPS Latitude",
    "GPS Longitude", "Path Lateral", "Fuel Level", "Wheel Speed", "Brakes Force",
    "Tyres Wear", "TyresPressure", "TyresTempCentre", "TyresTempLeft",
    "TyresTempRight", "Track Temperature", "Ambient Temperature",
]

EVENTS = [
    "Lap", "Lap Time", "Best LapTime", "Current LapTime", "Gear",
    "Current Sector", "Last Sector1", "Last Sector2", "In Pits",
    "Brake Bias Rear", "TyresCompound", "Yellow Flag State",
]


DEFAULT_DATABASE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "Circuit de Spa-Francorchamps_R_2026-11-29T12_58_50Z.duckdb"
)


def extract_data(database=DEFAULT_DATABASE):
    """Load selected tables unchanged, with units and channel frequencies.

    Each channels/events entry is a pandas DataFrame. Channels retain their
    own sampling rate; events retain their explicit ts column.
    """
    database = Path(database).resolve(strict=True)
    with duckdb.connect(str(database), read_only=True) as connection:
        available = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        missing = set(CHANNELS + EVENTS) - available
        if missing:
            raise ValueError(f"Missing tables: {', '.join(sorted(missing))}")
        channel_info = {
            name: {"frequency": frequency, "unit": unit}
            for name, frequency, unit in connection.execute(
                'SELECT * FROM "channelsList"'
            ).fetchall()
        }
        event_units = dict(connection.execute('SELECT * FROM "eventsList"').fetchall())
        return {
            "recording_start": connection.execute(
                'SELECT value FROM "GPS Time" LIMIT 1'
            ).fetchone()[0],
            "channels": {
                name: connection.execute(f"SELECT * FROM {identifier(name)}").fetchdf()
                for name in CHANNELS
            },
            "events": {
                name: connection.execute(f"SELECT * FROM {identifier(name)}").fetchdf()
                for name in EVENTS
            },
            "channel_info": {name: channel_info[name] for name in CHANNELS},
            "event_units": {name: event_units.get(name, "") for name in EVENTS},
            "metadata": dict(connection.execute('SELECT * FROM "metadata"').fetchall()),
        }


def get_lap_bounds(data, lap_number):
    """Return stored session timestamps for a complete lap's [start, end)."""
    laps = data["events"]["Lap"].sort_values("ts").reset_index(drop=True)
    matches = laps.index[laps["value"] == lap_number]
    if len(matches) != 1:
        raise ValueError(f"Expected one start for lap {lap_number}; found {len(matches)}")
    index = matches[0]
    if index + 1 >= len(laps):
        raise ValueError(f"Lap {lap_number} has no recorded end boundary")
    return float(laps.loc[index, "ts"]), float(laps.loc[index + 1, "ts"])


def get_laps(data):
    """Describe every recorded lap, including the out lap and final partial lap."""
    boundaries = data["events"]["Lap"].sort_values("ts").reset_index(drop=True)
    recording_end = max(
        float(data["recording_start"]) + len(data["channels"][name]) / info["frequency"]
        for name, info in data["channel_info"].items()
        if info["frequency"] and info["frequency"] > 0
    )
    times = data["events"]["Lap Time"].sort_values("ts")
    result = []
    for index, row in boundaries.iterrows():
        complete = index + 1 < len(boundaries)
        end = float(boundaries.iloc[index + 1]["ts"]) if complete else recording_end
        # Lap Time is emitted at the next lap boundary and describes the lap just finished.
        reported = times.loc[(times["ts"] - end).abs() < 0.1, "value"]
        duration = float(reported.iloc[-1]) if complete and len(reported) else end - float(row["ts"])
        result.append(dict(number=int(row["value"]), start=float(row["ts"]),
                           end=end, duration=duration, complete=complete,
                           out_lap=index == 0, best=False))
    candidates = [lap for lap in result if lap["complete"] and not lap["out_lap"] and lap["duration"] > 0]
    if candidates:
        min(candidates, key=lambda lap: lap["duration"])["best"] = True
    return result


def identifier(name):
    """Quote database identifiers, including channel names containing spaces."""
    return '"' + name.replace('"', '""') + '"'


def display(value):
    return "NULL" if value is None else str(value)


def export(database, output_dir):
    database = database.resolve(strict=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"{database.stem}_report.txt"
    full_path = output_dir / f"{database.stem}_full.txt"
    with duckdb.connect(str(database), read_only=True) as connection:
        tables = [row[0] for row in connection.execute("SHOW TABLES").fetchall()]
        channels = {
            name: (frequency, unit)
            for name, frequency, unit in connection.execute(
                'SELECT * FROM "channelsList"'
            ).fetchall()
        }
        events = dict(connection.execute('SELECT * FROM "eventsList"').fetchall())
        total_rows = 0
        with report_path.open("w", encoding="utf-8") as report, full_path.open(
            "w", encoding="utf-8", newline=""
        ) as full:
            for stream in (report,):
                stream.write(f"TELEMETRY EXPORT\nSource: {database}\n\n")
                stream.write(
                    "Values and units are preserved as stored. ts is the stored event timestamp.\n"
                    "Channels without ts retain their stored sample order; no timestamps are inferred.\n"
                    "value1..value4 retain original names; wheel order is not assumed.\n"
                    "NULL denotes a database null. No companion JSON was needed.\n\n"
                )
            report.write("SESSION METADATA\n" + "=" * 80 + "\n")
            metadata = connection.execute('SELECT * FROM "metadata"').fetchall()
            for key, value in metadata:
                if key != "CarSetup":
                    report.write(f"{key}: {value}\n")
            report.write(f"\nTables: {len(tables)}\nFull export: {full_path.name}\n\n")
            for table in tables:
                quoted = identifier(table)
                count = connection.execute(f"SELECT count(*) FROM {quoted}").fetchone()[0]
                total_rows += count
                cursor = connection.execute(f"SELECT * FROM {quoted}")
                columns = [(item[0], str(item[1])) for item in cursor.description]
                heading = f"\n{'=' * 80}\nTABLE: {table} | Rows: {count:,}\n"
                details = "Columns: " + ", ".join(f"{n} ({t})" for n, t in columns) + "\n"
                if table in channels:
                    frequency, unit = channels[table]
                    details += f"Sampling frequency: {frequency} Hz | Unit: {unit or '(unspecified)'}\n"
                elif table in events:
                    details += f"Event channel | Unit: {events[table] or '(unspecified)'}\n"
                full.write(f"[{table}]\n")
                writer = csv.writer(full, delimiter="\t", lineterminator="\n")
                writer.writerow([name for name, _ in columns])
                # Fetch bounded batches instead of loading the recording into memory.
                while batch := cursor.fetchmany(8192):
                    writer.writerows([[display(v) for v in row] for row in batch])
                full.write("\n")
                report.write(heading + details)
                if table == "metadata":
                    report.write("Metadata is shown above; complete car setup follows below.\n")
                    continue
                numeric = [name for name, kind in columns if kind not in ("VARCHAR", "BOOLEAN")]
                if numeric and table in channels:
                    expressions = ", ".join(
                        f"min({identifier(n)}), max({identifier(n)}), avg({identifier(n)})"
                        for n in numeric
                    )
                    stats = connection.execute(f"SELECT {expressions} FROM {quoted}").fetchone()
                    for index, name in enumerate(numeric):
                        low, high, mean = stats[index * 3:index * 3 + 3]
                        report.write(f"{name}: min={low}, max={high}, mean={mean}\n")
                limit = "" if table in events or table == "channelsList" else " LIMIT 5"
                rows = connection.execute(f"SELECT * FROM {quoted}{limit}").fetchall()
                report.write("All rows:\n" if not limit else "First 5 samples (or fewer):\n")
                report.write("\t".join(n for n, _ in columns) + "\n")
                for row in rows:
                    report.write("\t".join(display(v) for v in row) + "\n")
            report.write("\nCAR SETUP (stored JSON, formatted)\n" + "=" * 80 + "\n")
            setup = dict(metadata).get("CarSetup")
            if setup:
                try:
                    report.write(json.dumps(json.loads(setup), indent=2, ensure_ascii=False))
                except json.JSONDecodeError:
                    report.write(setup)
            report.write(f"\n\nTotal stored rows exported: {total_rows:,}\n")
    return report_path, full_path, total_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    report, full, rows = export(
        args.database, args.output_dir or args.database.parent / "exports"
    )
    print(f"Exported {rows:,} stored rows.\nReport: {report}\nFull data: {full}")


if __name__ == "__main__":
    main()
