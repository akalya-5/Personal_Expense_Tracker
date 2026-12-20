
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE = BASE_DIR / "database" / "expenses.db"


def get_connection():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            description TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT UNIQUE NOT NULL,
            amount REAL NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def add_expense(title, amount, category, date, description):
    conn = get_connection()

    conn.execute("""
        INSERT INTO expenses
        (title, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
    """, (title, amount, category, date, description))

    conn.commit()
    conn.close()


def get_all_expenses():
    conn = get_connection()

    expenses = conn.execute("""
        SELECT * FROM expenses
        ORDER BY date DESC, id DESC
    """).fetchall()

    conn.close()
    return expenses


def get_expense(expense_id):
    conn = get_connection()

    expense = conn.execute(
        "SELECT * FROM expenses WHERE id = ?",
        (expense_id,)
    ).fetchone()

    conn.close()
    return expense


def update_expense(expense_id, title, amount,
                   category, date, description):
    conn = get_connection()

    conn.execute("""
        UPDATE expenses
        SET title = ?, amount = ?, category = ?,
            date = ?, description = ?
        WHERE id = ?
    """, (title, amount, category, date,
          description, expense_id))

    conn.commit()
    conn.close()


def delete_expense(expense_id):
    conn = get_connection()

    conn.execute(
        "DELETE FROM expenses WHERE id = ?",
        (expense_id,)
    )

    conn.commit()
    conn.close()


def save_budget(month, amount):
    conn = get_connection()

    conn.execute("""
        INSERT INTO budgets (month, amount)
        VALUES (?, ?)
        ON CONFLICT(month)
        DO UPDATE SET amount = excluded.amount
    """, (month, amount))

    conn.commit()
    conn.close()


def get_budget(month):
    conn = get_connection()

    budget = conn.execute(
        "SELECT amount FROM budgets WHERE month = ?",
        (month,)
    ).fetchone()

    conn.close()
    return budget["amount"] if budget else 0
