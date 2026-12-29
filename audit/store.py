import os
from contextlib import contextmanager

import pymysql
import toolforge

name = os.environ.get("AUDIT_DB", "s57167__global_groups_audit_p")

tables = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT UNSIGNED NOT NULL PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        KEY name (name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
    """,
    """
    CREATE TABLE IF NOT EXISTS members (
        user_id INT UNSIGNED NOT NULL,
        grp VARCHAR(64) NOT NULL,
        since DATETIME NULL,
        expiry DATETIME NULL,
        PRIMARY KEY (user_id, grp),
        KEY grp (grp)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
    """,
    """
    CREATE TABLE IF NOT EXISTS activity (
        user_id INT UNSIGNED NOT NULL PRIMARY KEY,
        last_edit DATETIME NULL,
        last_edit_wiki VARCHAR(64) NULL,
        last_log DATETIME NULL,
        last_log_wiki VARCHAR(64) NULL,
        last_log_type VARCHAR(64) NULL,
        last_created DATETIME NULL,
        last_created_wiki VARCHAR(64) NULL,
        last_deleted DATETIME NULL,
        last_deleted_wiki VARCHAR(64) NULL,
        missing TEXT NULL,
        checked_at DATETIME NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
    """,
    """
    CREATE TABLE IF NOT EXISTS wikis (
        name VARCHAR(64) NOT NULL PRIMARY KEY,
        url VARCHAR(255) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
    """,
    """
    CREATE TABLE IF NOT EXISTS runs (
        id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
        job VARCHAR(32) NOT NULL,
        started_at DATETIME NOT NULL,
        finished_at DATETIME NULL,
        ok TINYINT(1) NULL,
        note TEXT NULL,
        KEY job (job, started_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin
    """,
)

# added later
columns = ("""
    ALTER TABLE activity
        ADD COLUMN IF NOT EXISTS last_interface DATETIME NULL,
        ADD COLUMN IF NOT EXISTS last_interface_wiki VARCHAR(64) NULL,
        ADD COLUMN IF NOT EXISTS interface_at DATETIME NULL,
        ADD COLUMN IF NOT EXISTS last_sysop DATETIME NULL,
        ADD COLUMN IF NOT EXISTS last_sysop_wiki VARCHAR(64) NULL,
        ADD COLUMN IF NOT EXISTS last_sysop_type VARCHAR(64) NULL,
        ADD COLUMN IF NOT EXISTS sysop_at DATETIME NULL,
        ADD COLUMN IF NOT EXISTS wiki_count INT UNSIGNED NULL
    """, "ALTER TABLE users ADD COLUMN IF NOT EXISTS locked TINYINT(1) NOT NULL DEFAULT 0")


@contextmanager
def open():
    # everything in one with block is saved together, or not at all
    connection = toolforge.toolsdb(name, connect_timeout=10, cursorclass=pymysql.cursors.DictCursor)
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    finally:
        connection.close()


def make_tables():
    with open() as cursor:
        for table in tables + columns:
            cursor.execute(table)
