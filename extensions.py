import os
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL")


def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL ortam değişkeni ayarlanmamış.")
    return psycopg2.connect(DATABASE_URL, sslmode="require")


def get_dict_cursor(conn):
    return conn.cursor(cursor_factory=RealDictCursor)


def init_db():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS employees (
                    id SERIAL PRIMARY KEY,
                    full_name VARCHAR(150) NOT NULL,
                    hire_date DATE NOT NULL,
                    carried_over_days INT DEFAULT 0,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP DEFAULT NOW()
                );
            """)
            cur.execute("""
                ALTER TABLE employees
                ADD COLUMN IF NOT EXISTS username VARCHAR(100) UNIQUE,
                ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255),
                ADD COLUMN IF NOT EXISTS role VARCHAR(20) DEFAULT 'employee',
                ADD COLUMN IF NOT EXISTS email VARCHAR(150);
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS leave_usages (
                    id SERIAL PRIMARY KEY,
                    employee_id INT REFERENCES employees(id) ON DELETE CASCADE,
                    leave_date DATE NOT NULL,
                    note VARCHAR(255),
                    UNIQUE(employee_id, leave_date)
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS leave_requests (
                    id SERIAL PRIMARY KEY,
                    employee_id INT REFERENCES employees(id) ON DELETE CASCADE,
                    start_date DATE NOT NULL,
                    end_date DATE NOT NULL,
                    skip_sunday BOOLEAN DEFAULT TRUE,
                    note VARCHAR(255),
                    status VARCHAR(20) DEFAULT 'pending',
                    admin_note VARCHAR(255),
                    created_at TIMESTAMP DEFAULT NOW(),
                    reviewed_at TIMESTAMP
                );
            """)
        conn.commit()
