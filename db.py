"""Database connection. Settings come from the .env file (so the password is not in the code)."""
import os
from pathlib import Path
from mysql.connector import pooling

# Read the .env file: every line looks like NAME=value
env_file = Path(__file__).resolve().parent / '.env'
if env_file.exists():
    for line in env_file.read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.startswith('#'):
            name, value = line.split('=', 1)
            os.environ.setdefault(name.strip(), value.strip())

pool = None


def connect():
    global pool
    if pool is None:
        pool = pooling.MySQLConnectionPool(
            pool_name='mis', pool_size=5,
            host=os.getenv('DB_HOST', 'localhost'), port=int(os.getenv('DB_PORT', '3306')),
            user=os.getenv('DB_USER', 'root'), password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'air_quality_mis'))
    return pool.get_connection()


def query(sql, params=(), one=False):
    """Run a SELECT. Returns a list of rows (each row is a dictionary), or one row if one=True."""
    conn = connect()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
        conn.commit()
        if one:
            return rows[0] if rows else None
        return rows
    finally:
        cur.close()
        conn.close()


def run_steps(steps):
    """Run INSERT / UPDATE statements together: either all are saved or none.
    steps is a list of (sql, values). Returns the new row id of each step."""
    conn = connect()
    cur = conn.cursor()
    try:
        ids = []
        for sql, values in steps:
            cur.execute(sql, values)
            ids.append(cur.lastrowid)
        conn.commit()
        return ids
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
