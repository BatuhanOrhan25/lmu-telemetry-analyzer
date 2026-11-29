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


DEFAULT_DATABASE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "Circuit de Spa-Francorchamps_R_2026-11-29T12_58_50Z.duckdb"
)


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
            for stream in (report, full):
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
                full.write(heading + details)
                writer = csv.writer(full, delimiter="\t", lineterminator="\n")
                writer.writerow([name for name, _ in columns])
                # Fetch bounded batches instead of loading the recording into memory.
                while batch := cursor.fetchmany(8192):
                    writer.writerows([[display(v) for v in row] for row in batch])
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
