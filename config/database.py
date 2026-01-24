from contextlib import contextmanager
from typing import Optional

import psycopg
from psycopg.rows import dict_row

from config.settings import settings


class Database:
    def __init__(self):
        self.connection_string = settings.DATABASE_URL

    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        if not self.connection_string:
            raise ValueError(
                "DATABASE_URL is not set. Please set it in your .env file or environment variables."
            )
        
        try:
            # For Supabase, we need SSL enabled
            # Check if connection string contains supabase
            sslmode = "require"
            if "supabase" in self.connection_string.lower():
                # Supabase requires SSL but connection string might not include it
                # Add sslmode=require if not already present
                if "sslmode=" not in self.connection_string.lower():
                    conn_string = self.connection_string
                    # Add sslmode parameter
                    if "?" in conn_string:
                        conn_string += "&sslmode=require"
                    else:
                        conn_string += "?sslmode=require"
                else:
                    conn_string = self.connection_string
            else:
                conn_string = self.connection_string
            
            conn = psycopg.connect(
                conn_string,
                row_factory=dict_row,
                prepare_threshold=0,
                connect_timeout=10,  # 10 second connection timeout
                # Keepalive settings to prevent connection drops during long operations
                keepalives=1,
                keepalives_idle=30,  # Send keepalive after 30 seconds idle
                keepalives_interval=10,  # Retry every 10 seconds
                keepalives_count=5,  # Give up after 5 failed attempts
            )
        except (psycopg.errors.ConnectionTimeout, psycopg.OperationalError) as e:
            error_msg = str(e)
            if "timeout" in error_msg.lower():
                raise ConnectionError(
                    f"Database connection timeout. Unable to connect to database.\n"
                    f"Connection: {self._mask_connection_string()}\n"
                    f"Please check:\n"
                    f"1. Database server is running\n"
                    f"2. DATABASE_URL is correct in .env file\n"
                    f"3. Network/firewall allows connection\n"
                    f"4. Database port is accessible"
                ) from e
            else:
                raise ConnectionError(
                    f"Database connection error: {error_msg}\n"
                    f"Connection: {self._mask_connection_string()}\n"
                    f"Please verify DATABASE_URL is correct."
                ) from e
        except Exception as e:
            # Catch any other connection-related errors
            error_msg = str(e)
            if "connection" in error_msg.lower() or "timeout" in error_msg.lower():
                raise ConnectionError(
                    f"Database connection failed: {error_msg}\n"
                    f"Connection: {self._mask_connection_string()}"
                ) from e
            raise
        
        try:
            yield conn
            conn.commit()
        except Exception as e:
            # Only try rollback if connection is still alive
            try:
                # Check if connection is still valid before rollback
                conn.rollback()
            except (psycopg.OperationalError, AttributeError, Exception):
                # Connection already lost or closed, skip rollback
                pass
            raise e
        finally:
            try:
                conn.close()
            except Exception:
                # Connection already closed, ignore
                pass
    
    def _mask_connection_string(self) -> str:
        """Return connection string with password masked for error messages"""
        if not self.connection_string:
            return "<not set>"
        # Mask password in connection string
        if "password=" in self.connection_string.lower():
            import re
            return re.sub(
                r"(password=)([^;]+)", 
                r"\1****", 
                self.connection_string, 
                flags=re.IGNORECASE
            )
        return self.connection_string

    @contextmanager
    def get_cursor(self):
        """Context manager for database cursors"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                yield cursor
            finally:
                cursor.close()

    def execute_query(self, query: str, params: Optional[tuple] = None, fetch: bool = False):
        """Execute a query and optionally fetch results"""
        with self.get_cursor() as cursor:
            cursor.execute(query, params, prepare=False)
            if fetch:
                return cursor.fetchall()
            return None

    def execute_many(self, query: str, params_list: list):
        """
        Execute a query with multiple parameter sets (atomic batch execution)

        Args:
            query: SQL query with parameter placeholders
            params_list: List of parameter tuples/dicts for each execution

        Note:
            Uses executemany for atomic batch execution. If any insert fails,
            the entire batch is rolled back to maintain data consistency.
        """
        if not params_list:
            return

        with self.get_cursor() as cursor:
            # Use executemany for atomic batch execution
            # This is more efficient and provides transaction atomicity
            cursor.executemany(query, params_list)


db = Database()
