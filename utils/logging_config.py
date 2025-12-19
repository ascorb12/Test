"""Logging configuration for D365 Record Saver."""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional


class RunLogger:
    """Manages logging for application runs."""

    def __init__(self, run_id: Optional[int] = None):
        """Initialize logger with optional run_id for per-run logging."""
        self.run_id = run_id
        self.run_dir = None

        # Create logs directory
        self.logs_dir = Path("logs")
        self.logs_dir.mkdir(exist_ok=True)

        # If run_id provided, create run-specific directory
        if run_id:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.run_dir = self.logs_dir / f"run_{timestamp}"
            self.run_dir.mkdir(exist_ok=True)

        self._setup_loggers()

    def _setup_loggers(self):
        """Setup application and run-specific loggers."""
        # Main app logger
        self.app_logger = logging.getLogger("d365_record_saver")
        self.app_logger.setLevel(logging.INFO)
        self.app_logger.handlers.clear()

        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        self.app_logger.addHandler(console_handler)

        # Main log file
        app_log_file = self.logs_dir / "app.log"
        file_handler = logging.FileHandler(app_log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s.%(msecs)03d | %(levelname)-8s | %(name)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        self.app_logger.addHandler(file_handler)

        # Run-specific loggers if run_dir exists
        if self.run_dir:
            # Run log
            self.run_logger = logging.getLogger(f"run_{self.run_id}")
            self.run_logger.setLevel(logging.DEBUG)
            self.run_logger.handlers.clear()

            run_log_file = self.run_dir / "run.log"
            run_handler = logging.FileHandler(run_log_file, encoding='utf-8')
            run_handler.setLevel(logging.DEBUG)
            run_formatter = logging.Formatter(
                '%(asctime)s.%(msecs)03d | %(levelname)-8s | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            run_handler.setFormatter(run_formatter)
            self.run_logger.addHandler(run_handler)

            # Error log
            self.error_logger = logging.getLogger(f"errors_{self.run_id}")
            self.error_logger.setLevel(logging.ERROR)
            self.error_logger.handlers.clear()

            error_log_file = self.run_dir / "errors.log"
            error_handler = logging.FileHandler(error_log_file, encoding='utf-8')
            error_handler.setLevel(logging.ERROR)
            error_handler.setFormatter(run_formatter)
            self.error_logger.addHandler(error_handler)
        else:
            self.run_logger = self.app_logger
            self.error_logger = self.app_logger

    def log_record_start(self, browser_id: int, entity: str,
                        record_guid: str, record_name: str):
        """Log start of record processing."""
        msg = f"Browser-{browser_id:02d} | {entity} | {record_guid} | {record_name} | Starting..."
        self.run_logger.info(msg)

    def log_record_success(self, browser_id: int, entity: str,
                          record_guid: str, record_name: str,
                          duration: float):
        """Log successful record save."""
        msg = (f"Browser-{browser_id:02d} | {entity} | {record_guid} | "
               f"{record_name} | Save successful | {duration:.1f}s")
        self.run_logger.info(msg)

    def log_record_error(self, browser_id: int, entity: str,
                        record_guid: str, record_name: str,
                        error: str, duration: float):
        """Log record save error."""
        msg = (f"Browser-{browser_id:02d} | {entity} | {record_guid} | "
               f"{record_name} | {error} | {duration:.1f}s")
        self.run_logger.error(msg)
        self.error_logger.error(msg)

    def log_record_skip(self, browser_id: int, entity: str,
                       record_guid: str, record_name: str, reason: str):
        """Log skipped record."""
        msg = (f"Browser-{browser_id:02d} | {entity} | {record_guid} | "
               f"{record_name} | Skipped | {reason}")
        self.run_logger.warning(msg)

    def log_browser_status(self, browser_id: int, status: str, details: str = ""):
        """Log browser status change."""
        msg = f"Browser-{browser_id:02d} | {status}"
        if details:
            msg += f" | {details}"
        self.run_logger.info(msg)

    def log_run_start(self, entity: str, total_records: int,
                     parallel_browsers: int):
        """Log run start."""
        msg = (f"Run started | Entity: {entity} | "
               f"Records: {total_records:,} | Browsers: {parallel_browsers}")
        self.app_logger.info(msg)
        self.run_logger.info(msg)

    def log_run_complete(self, stats: dict):
        """Log run completion with statistics."""
        msg = (f"Run completed | Total: {stats['total_records']:,} | "
               f"Success: {stats['successful']:,} | "
               f"Failed: {stats['failed']:,} | "
               f"Skipped: {stats['skipped']:,}")
        self.app_logger.info(msg)
        self.run_logger.info(msg)

    def log_throttling_detected(self, action_taken: str):
        """Log throttling detection."""
        msg = f"THROTTLING DETECTED | Action: {action_taken}"
        self.app_logger.warning(msg)
        self.run_logger.warning(msg)
        self.error_logger.warning(msg)

    def log_health_check(self, check_type: str, result: str):
        """Log health check result."""
        msg = f"Health Check | {check_type} | {result}"
        self.run_logger.debug(msg)

    def log_session_expired(self, browser_id: int):
        """Log session expiration."""
        msg = f"Browser-{browser_id:02d} | SESSION EXPIRED | Re-authentication required"
        self.app_logger.error(msg)
        self.run_logger.error(msg)
        self.error_logger.error(msg)

    def get_run_log_path(self) -> Optional[Path]:
        """Get path to run log file."""
        if self.run_dir:
            return self.run_dir / "run.log"
        return None

    def get_error_log_path(self) -> Optional[Path]:
        """Get path to error log file."""
        if self.run_dir:
            return self.run_dir / "errors.log"
        return None

    def get_summary_path(self) -> Optional[Path]:
        """Get path to summary JSON file."""
        if self.run_dir:
            return self.run_dir / "summary.json"
        return None


def get_logger(name: str = "d365_record_saver") -> logging.Logger:
    """Get a logger instance."""
    return logging.getLogger(name)
