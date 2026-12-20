
from modules.expense import get_connection


def get_total_expense():
    conn = get_connection()

    result = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses"
    ).fetchone()

    conn.close()
    return result[0]


def get_monthly_expense(month):
    conn = get_connection()

    result = conn.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM expenses
        WHERE substr(date, 1, 7) = ?
    """, (month,)).fetchone()

    conn.close()
    return result[0]


def get_category_expenses():
    conn = get_connection()

    results = conn.execute("""
        SELECT category, SUM(amount) AS total
        FROM expenses
        GROUP BY category
        ORDER BY total DESC
    """).fetchall()

    conn.close()
    return results


def get_monthly_expenses():
    conn = get_connection()

    results = conn.execute("""
        SELECT substr(date, 1, 7) AS month,
               SUM(amount) AS total
        FROM expenses
        GROUP BY month
        ORDER BY month DESC
    """).fetchall()

    conn.close()
    return results
