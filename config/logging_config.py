"""
Logging configuration for FirstLook
Provides structured logging with different levels per environment
"""

import logging
import logging.handlers
import sys
from pathlib import Path
import os


def setup_logging(environment: str = None, log_level: str = None):
    """
    Configure logging for the application

    Args:
        environment: Environment name ('development', 'production', 'test')
        log_level: Override log level ('DEBUG', 'INFO', 'WARNING', 'ERROR')
    """
    if environment is None:
        environment = os.getenv('ENVIRONMENT', 'development')

    if log_level is None:
        # Default log levels per environment
        if environment == 'production':
            log_level = 'INFO'
        elif environment == 'test':
            log_level = 'WARNING'
        else:  # development
            log_level = 'DEBUG'

    # Convert string to logging level
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Create logs directory if it doesn't exist
    log_dir = Path('logs')
    log_dir.mkdir(exist_ok=True)

    # Root logger configuration
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove existing handlers to avoid duplicates
    root_logger.handlers = []

    # Console handler with color formatting (development)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)

    if environment == 'development':
        # Detailed format for development
        console_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    else:
        # Simpler format for production
        console_format = logging.Formatter(
            '%(levelname)s - %(name)s - %(message)s'
        )

    console_handler.setFormatter(console_format)
    root_logger.addHandler(console_handler)

    # File handler for all logs
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / 'firstlook.log',
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)  # Always log DEBUG to file
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    root_logger.addHandler(file_handler)

    # Error file handler for errors only
    error_handler = logging.handlers.RotatingFileHandler(
        log_dir / 'errors.log',
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_format)
    root_logger.addHandler(error_handler)

    # Set log levels for third-party libraries to reduce noise
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('psycopg').setLevel(logging.WARNING)

    # Log initial configuration
    root_logger.info(
        f"Logging configured: environment={environment}, level={log_level}"
    )


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger for a specific module

    Args:
        name: Name of the module (usually __name__)

    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


# Auto-configure logging on import (can be overridden)
setup_logging()
