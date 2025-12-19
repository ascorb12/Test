"""SQLite database for tracking progress and runs."""

import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path
from contextlib import contextmanager


class ProgressTracker:
    """Manages SQLite database for tracking run progress and record status."""

    def __init__(self, db_path: str = "progress.db"):
        """Initialize tracker with database path."""
        self.db_path = db_path
        self._init_database()

    @contextmanager
    def _get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Enable column access by name
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    def _init_database(self):
        """Create tables if they don't exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Runs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    entity_name TEXT,
                    total_records INTEGER,
                    parallel_browsers INTEGER,
                    status TEXT,
                    config_json TEXT
                )
            """)

            # Records table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER,
                    record_guid TEXT,
                    record_name TEXT,
                    entity_name TEXT,
                    status TEXT,
                    attempts INTEGER DEFAULT 0,
                    error_message TEXT,
                    screenshot_path TEXT,
                    processed_at TIMESTAMP,
                    duration_seconds REAL,
                    FOREIGN KEY (run_id) REFERENCES runs(id)
                )
            """)

            # Indexes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_records_status
                ON records(run_id, status)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_records_guid
                ON records(record_guid)
            """)

    def create_run(self, entity_name: str, total_records: int,
                   parallel_browsers: int, config: Dict) -> int:
        """Create a new run and return run_id."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO runs (started_at, entity_name, total_records,
                                parallel_browsers, status, config_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                entity_name,
                total_records,
                parallel_browsers,
                'running',
                json.dumps(config)
            ))
            return cursor.lastrowid

    def add_records(self, run_id: int, records: List[Dict]):
        """Add records to track for a run."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT INTO records (run_id, record_guid, record_name,
                                   entity_name, status, attempts)
                VALUES (?, ?, ?, ?, 'pending', 0)
            """, [
                (run_id, r['id'], r.get('name', ''), r.get('entity', ''))
                for r in records
            ])

    def update_record_status(self, run_id: int, record_guid: str,
                            status: str, error_message: str = None,
                            screenshot_path: str = None,
                            duration_seconds: float = None):
        """Update status of a specific record."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE records
                SET status = ?,
                    error_message = ?,
                    screenshot_path = ?,
                    processed_at = ?,
                    duration_seconds = ?,
                    attempts = attempts + 1
                WHERE run_id = ? AND record_guid = ?
            """, (
                status,
                error_message,
                screenshot_path,
                datetime.now().isoformat(),
                duration_seconds,
                run_id,
                record_guid
            ))

    def get_pending_records(self, run_id: int, limit: int = None) -> List[Dict]:
        """Get pending records for a run."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = """
                SELECT record_guid, record_name, entity_name, attempts
                FROM records
                WHERE run_id = ? AND status = 'pending'
                ORDER BY id
            """
            if limit:
                query += f" LIMIT {limit}"

            cursor.execute(query, (run_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_failed_records(self, run_id: int) -> List[Dict]:
        """Get failed records for retry."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT record_guid, record_name, entity_name,
                       error_message, attempts
                FROM records
                WHERE run_id = ? AND status = 'failed'
                ORDER BY id
            """, (run_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_run_stats(self, run_id: int) -> Dict:
        """Get statistics for a run."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Count by status
            cursor.execute("""
                SELECT status, COUNT(*) as count
                FROM records
                WHERE run_id = ?
                GROUP BY status
            """, (run_id,))

            status_counts = {row['status']: row['count']
                           for row in cursor.fetchall()}

            # Get run info
            cursor.execute("""
                SELECT * FROM runs WHERE id = ?
            """, (run_id,))
            run_info = dict(cursor.fetchone())

            # Calculate stats
            total = run_info['total_records']
            completed = status_counts.get('success', 0)
            failed = status_counts.get('failed', 0)
            skipped = status_counts.get('skipped', 0)
            pending = status_counts.get('pending', 0)
            processing = status_counts.get('processing', 0)

            # Average duration
            cursor.execute("""
                SELECT AVG(duration_seconds) as avg_duration
                FROM records
                WHERE run_id = ? AND duration_seconds IS NOT NULL
            """, (run_id,))
            avg_duration = cursor.fetchone()['avg_duration'] or 0

            return {
                'run_id': run_id,
                'entity_name': run_info['entity_name'],
                'total_records': total,
                'completed': completed,
                'successful': completed,
                'failed': failed,
                'skipped': skipped,
                'pending': pending,
                'processing': processing,
                'parallel_browsers': run_info['parallel_browsers'],
                'status': run_info['status'],
                'started_at': run_info['started_at'],
                'completed_at': run_info['completed_at'],
                'avg_duration_seconds': avg_duration
            }

    def update_run_status(self, run_id: int, status: str):
        """Update run status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            completed_at = datetime.now().isoformat() if status in ['completed', 'stopped'] else None
            cursor.execute("""
                UPDATE runs
                SET status = ?, completed_at = ?
                WHERE id = ?
            """, (status, completed_at, run_id))

    def get_incomplete_runs(self) -> List[Dict]:
        """Get runs that are not completed."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT r.id, r.entity_name, r.started_at, r.total_records,
                       COUNT(CASE WHEN rec.status = 'pending' THEN 1 END) as remaining
                FROM runs r
                LEFT JOIN records rec ON r.id = rec.run_id
                WHERE r.status IN ('running', 'paused')
                GROUP BY r.id
                ORDER BY r.started_at DESC
            """)
            return [dict(row) for row in cursor.fetchall()]

    def get_error_breakdown(self, run_id: int) -> Dict[str, int]:
        """Get breakdown of errors by type."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT error_message, COUNT(*) as count
                FROM records
                WHERE run_id = ? AND status = 'failed'
                      AND error_message IS NOT NULL
                GROUP BY error_message
                ORDER BY count DESC
            """, (run_id,))

            return {row['error_message']: row['count']
                   for row in cursor.fetchall()}

    def export_to_csv(self, run_id: int, output_path: str,
                     errors_only: bool = False):
        """Export records to CSV."""
        import csv

        with self._get_connection() as conn:
            cursor = conn.cursor()
            query = """
                SELECT record_guid, record_name, entity_name, status,
                       error_message, attempts, processed_at,
                       duration_seconds, screenshot_path
                FROM records
                WHERE run_id = ?
            """
            if errors_only:
                query += " AND status = 'failed'"
            query += " ORDER BY id"

            cursor.execute(query, (run_id,))

            with open(output_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'record_guid', 'record_name', 'entity_name', 'status',
                    'error_message', 'attempts', 'processed_at',
                    'duration_seconds', 'screenshot_path'
                ])

                for row in cursor.fetchall():
                    writer.writerow([
                        row['record_guid'],
                        row['record_name'],
                        row['entity_name'],
                        row['status'],
                        row['error_message'] or '',
                        row['attempts'],
                        row['processed_at'] or '',
                        row['duration_seconds'] or '',
                        row['screenshot_path'] or ''
                    ])

    def generate_summary_json(self, run_id: int, output_path: str):
        """Generate summary JSON report."""
        stats = self.get_run_stats(run_id)
        error_breakdown = self.get_error_breakdown(run_id)

        # Calculate duration
        if stats['started_at'] and stats['completed_at']:
            start = datetime.fromisoformat(stats['started_at'])
            end = datetime.fromisoformat(stats['completed_at'])
            duration_hours = (end - start).total_seconds() / 3600
        else:
            duration_hours = None

        summary = {
            'run_id': run_id,
            'entity': stats['entity_name'],
            'started': stats['started_at'],
            'completed': stats['completed_at'],
            'total_records': stats['total_records'],
            'successful': stats['successful'],
            'failed': stats['failed'],
            'skipped': stats['skipped'],
            'pending': stats['pending'],
            'total_duration_hours': duration_hours,
            'avg_seconds_per_record': stats['avg_duration_seconds'],
            'parallel_browsers': stats['parallel_browsers'],
            'error_breakdown': error_breakdown
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2)

        return summary

    def mark_record_processing(self, run_id: int, record_guid: str):
        """Mark record as currently being processed."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE records
                SET status = 'processing'
                WHERE run_id = ? AND record_guid = ?
            """, (run_id, record_guid))

    def reset_processing_records(self, run_id: int):
        """Reset 'processing' records back to 'pending' (for crash recovery)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE records
                SET status = 'pending'
                WHERE run_id = ? AND status = 'processing'
            """, (run_id,))
