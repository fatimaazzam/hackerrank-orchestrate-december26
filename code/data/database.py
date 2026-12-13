
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import closing


class Database:

    def __init__(self, database_path: str):
        self.database_path = Path(database_path)

    # Returns multiple database records
    def fetch_all(
        self, query: str, params: tuple = ()
    ) -> List[Dict[str, Any]]:

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row

            cursor = connection.execute(query, params)

            return [dict(row) for row in cursor.fetchall()]

    # Returns a single database record or None
    def fetch_one(
        self, query: str, params: tuple = ()
    ) -> Optional[Dict[str, Any]]:

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row

            cursor = connection.execute(query, params)

            row = cursor.fetchone()

            return dict(row) if row else None
