"""Frame-by-frame index: stores frames, events and alerts in SQLite and queries them.

Usage (query tool):
    python -m src.indexer --kind truck
    python -m src.indexer --start "2026-12-01 22:00" --end "2026-12-01 23:59"
    python -m src.indexer --alerts --severity HIGH
    python -m src.indexer --search fence
"""
import argparse
import sqlite3
from datetime import datetime

from src.models import Alert, Event, Frame

TS_FORMAT = "%Y-%m-%d %H:%M:%S"   # sorts alphabetically in time order

SCHEMA = """
CREATE TABLE IF NOT EXISTS frames (
    frame_id    INTEGER PRIMARY KEY,
    timestamp   TEXT NOT NULL,
    zone        TEXT NOT NULL,
    description TEXT NOT NULL,
    source      TEXT,
    latitude    REAL,
    longitude   REAL,
    altitude_m  REAL,
    battery_pct REAL
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id    INTEGER REFERENCES frames(frame_id),
    timestamp   TEXT NOT NULL,
    zone        TEXT NOT NULL,
    object_type TEXT NOT NULL,
    kind        TEXT,
    label       TEXT NOT NULL,
    color       TEXT,
    visit_count INTEGER
);
CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id    INTEGER REFERENCES frames(frame_id),
    timestamp   TEXT NOT NULL,
    zone        TEXT NOT NULL,
    rule_name   TEXT NOT NULL,
    severity    TEXT NOT NULL,
    message     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_frames_time  ON frames(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_time  ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_kind  ON events(kind);
CREATE INDEX IF NOT EXISTS idx_events_type  ON events(object_type);
CREATE INDEX IF NOT EXISTS idx_alerts_time  ON alerts(timestamp);
CREATE INDEX IF NOT EXISTS idx_alerts_sev   ON alerts(severity);
"""


def to_ts(value: datetime | str) -> str:
    """Normalise a datetime or a string like '2026-12-01 22:00' to TS_FORMAT."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.strftime(TS_FORMAT)


class Indexer:
    def __init__(self, db_path: str = ":memory:"):
        # ":memory:" = temporary database in RAM (used by tests)
        # check_same_thread=False: the LangChain agent runs tools in worker threads.
        # Safe here because Python's sqlite3 is built in serialized (thread-safe) mode.
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row   # rows behave like dicts: row["zone"]
        self.conn.executescript(SCHEMA)

    # ---------- writing ----------

    def reset(self):
        """Delete all rows (start a fresh patrol)."""
        self.conn.executescript("DELETE FROM alerts; DELETE FROM events; DELETE FROM frames;")
        self.conn.commit()

    def add_frame(self, frame: Frame, events: list[Event], alerts: list[Alert], commit: bool = True):
        t = frame.telemetry
        self.conn.execute(
            "INSERT INTO frames (frame_id, timestamp, zone, description, source, "
            "latitude, longitude, altitude_m, battery_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (frame.frame_id, to_ts(frame.timestamp), frame.zone, frame.description, frame.source,
             t.latitude, t.longitude, t.altitude_m, t.battery_pct),
        )
        self.conn.executemany(
            "INSERT INTO events (frame_id, timestamp, zone, object_type, kind, label, color, visit_count) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(e.frame_id, to_ts(e.timestamp), e.zone, e.object_type, e.kind, e.label, e.color, e.visit_count)
             for e in events],
        )
        self.conn.executemany(
            "INSERT INTO alerts (frame_id, timestamp, zone, rule_name, severity, message) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(a.frame_id, to_ts(a.timestamp), frame.zone, a.rule_name, a.severity, a.message)
             for a in alerts],
        )
        if commit:
            self.conn.commit()

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---------- reading ----------

    def _query(self, sql: str, params: list) -> list[dict]:
        return [dict(row) for row in self.conn.execute(sql, params)]

    @staticmethod
    def _add_time_filters(sql: str, params: list, start, end) -> str:
        start_ts = to_ts(start) if start else None
        end_ts = to_ts(end) if end else None
        if start_ts and end_ts and start_ts > end_ts:
            # Window wraps past midnight (e.g. 22:00-05:00): match either side.
            # Valid because one patrol covers a single day.
            sql += " AND (timestamp >= ? OR timestamp <= ?)"
            params.extend([start_ts, end_ts])
            return sql
        if start_ts:
            sql += " AND timestamp >= ?"
            params.append(start_ts)
        if end_ts:
            sql += " AND timestamp <= ?"
            params.append(end_ts)
        return sql

    def get_events(self, object_type=None, kind=None, label=None, zone=None,
                   start=None, end=None, limit=100) -> list[dict]:
        """Events filtered by any combination of type, kind, label text, zone and time."""
        sql, params = "SELECT * FROM events WHERE 1=1", []   # 1=1 lets us append "AND ..." freely
        if object_type:
            sql += " AND object_type = ?"
            params.append(object_type)
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if label:
            sql += " AND label LIKE ?"          # LIKE is case-insensitive in SQLite
            params.append(f"%{label}%")
        if zone:
            sql += " AND zone = ? COLLATE NOCASE"
            params.append(zone)
        sql = self._add_time_filters(sql, params, start, end)
        sql += " ORDER BY timestamp LIMIT ?"
        params.append(limit)
        return self._query(sql, params)

    def get_alerts(self, severity=None, rule_name=None, start=None, end=None, limit=100) -> list[dict]:
        sql, params = "SELECT * FROM alerts WHERE 1=1", []
        if severity:
            sql += " AND severity = ?"
            params.append(severity.upper())
        if rule_name:
            sql += " AND rule_name = ?"
            params.append(rule_name)
        sql = self._add_time_filters(sql, params, start, end)
        sql += " ORDER BY timestamp LIMIT ?"
        params.append(limit)
        return self._query(sql, params)

    def get_frames(self, start=None, end=None, limit=100) -> list[dict]:
        sql, params = "SELECT * FROM frames WHERE 1=1", []
        sql = self._add_time_filters(sql, params, start, end)
        sql += " ORDER BY timestamp LIMIT ?"
        params.append(limit)
        return self._query(sql, params)

    def search_frames(self, text: str, limit=100) -> list[dict]:
        """Free-text search in frame descriptions (full scan: no index can help LIKE '%x%')."""
        return self._query("SELECT * FROM frames WHERE description LIKE ? ORDER BY timestamp LIMIT ?",
                           [f"%{text}%", limit])
    def time_range(self) -> tuple[str | None, str | None]:
        """First and last frame timestamps of the patrol."""
        row = self.conn.execute("SELECT MIN(timestamp), MAX(timestamp) FROM frames").fetchone()
        return row[0], row[1]

    def repeat_vehicles(self) -> list[dict]:
        """Vehicles seen on more than one visit, most visits first."""
        return self._query(
            "SELECT label, MAX(visit_count) AS visits FROM events "
            "WHERE object_type = 'vehicle' GROUP BY label HAVING MAX(visit_count) > 1 "
            "ORDER BY visits DESC", [])
    def stats(self) -> dict:
        count = lambda sql: self.conn.execute(sql).fetchone()[0]
        return {
            "frames": count("SELECT COUNT(*) FROM frames"),
            "events": count("SELECT COUNT(*) FROM events"),
            "alerts": count("SELECT COUNT(*) FROM alerts"),
            "events_by_type": dict(self.conn.execute(
                "SELECT object_type, COUNT(*) FROM events GROUP BY object_type").fetchall()),
            "alerts_by_severity": dict(self.conn.execute(
                "SELECT severity, COUNT(*) FROM alerts GROUP BY severity").fetchall()),
        }


def main():
    p = argparse.ArgumentParser(description="Query the frame index.")
    p.add_argument("--db", default="patrol.db")
    p.add_argument("--kind", help="truck, car, van, person, dog...")
    p.add_argument("--object", help="person, vehicle or animal")
    p.add_argument("--label", help="text inside the label, e.g. 'ford'")
    p.add_argument("--zone")
    p.add_argument("--start", help="e.g. '2026-12-01 22:00'")
    p.add_argument("--end")
    p.add_argument("--alerts", action="store_true", help="query alerts instead of events")
    p.add_argument("--severity")
    p.add_argument("--search", help="free-text search in frame descriptions")
    args = p.parse_args()

    idx = Indexer(args.db)
    if args.alerts:
        rows = idx.get_alerts(severity=args.severity, start=args.start, end=args.end)
        for r in rows:
            print(f"{r['timestamp']} | {r['severity']:<6} | {r['message']}")
    elif args.search:
        rows = idx.search_frames(args.search)
        for r in rows:
            print(f"{r['timestamp']} | {r['zone']:<15} | {r['description']}")
    else:
        rows = idx.get_events(object_type=args.object, kind=args.kind, label=args.label,
                              zone=args.zone, start=args.start, end=args.end)
        for r in rows:
            print(f"{r['timestamp']} | {r['zone']:<15} | {r['label']} (visit {r['visit_count']})")
    print(f"{len(rows)} result(s)")
    idx.close()


if __name__ == "__main__":
    main()