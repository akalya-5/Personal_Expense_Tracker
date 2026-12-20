import os
import sqlite3
import threading
import webbrowser
import json
import calendar
from datetime import date, datetime, timedelta

from flask import Flask, render_template_string, request, url_for
from werkzeug.serving import make_server, WSGIRequestHandler

# =====================================================
# DATABASE SETUP
# =====================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FOLDER = os.path.join(BASE_DIR, "database")
os.makedirs(DB_FOLDER, exist_ok=True)

DB = os.path.join(DB_FOLDER, "expenses.db")

app = Flask(__name__)
server_started = False


def connect_db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def create_tables():
    with connect_db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS expenses(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS incomes(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS monthly_limits(
                month TEXT PRIMARY KEY,
                amount REAL NOT NULL
            )
        """)


def money(amount):
    return "₹{:,.2f}".format(float(amount or 0))


# =====================================================
# DATE FUNCTIONS
# =====================================================

def normalize_date(value):
    if not value:
        return ""

    value = str(value).strip()

    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass

    return ""


def ask_date():
    while True:
        value = input("Date (DD-MM-YYYY): ").strip()
        result = normalize_date(value)

        if result:
            return result

        print("Correct date format: DD-MM-YYYY")


def ask_amount():
    while True:
        try:
            value = float(input("Amount (₹): "))
            if value > 0:
                return value
            print("Amount zero-vai vida adhigama irukkanum.")
        except ValueError:
            print("Number mattum enter pannunga.")


# =====================================================
# TERMINAL ENTRY FUNCTIONS
# =====================================================

def add_entry(table, title):
    print("\n========== ADD {} ==========".format(title.upper()))

    while True:
        try:
            count = int(input(
                "How many {} entries add pannanum? ".format(title.lower())
            ))
            if count > 0:
                break
            print("1 or more entries enter pannunga.")
        except ValueError:
            print("Number mattum enter pannunga.")

    for i in range(1, count + 1):
        print("\n---------- {} ENTRY {} of {} ----------".format(
            title.upper(), i, count
        ))

        entry_date = ask_date()
        category = input("Category: ").strip()

        while not category:
            category = input("Category enter pannunga: ").strip()

        amount = ask_amount()
        description = input("Description: ").strip()

        with connect_db() as con:
            con.execute(
                "INSERT INTO {} (date,category,amount,description) VALUES (?,?,?,?)".format(table),
                (entry_date, category, amount, description)
            )

        print("{} entry saved successfully!".format(title))

    print("All {} entries saved!".format(title))


def set_limit():
    print("\n========== SET MONTHLY LIMIT ==========")

    month = input("Month (YYYY-MM, example 2026-12): ").strip()

    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        print("Month format: YYYY-MM")
        return

    amount = ask_amount()

    with connect_db() as con:
        con.execute("""
            INSERT INTO monthly_limits(month,amount)
            VALUES(?,?)
            ON CONFLICT(month)
            DO UPDATE SET amount=excluded.amount
        """, (month, amount))

    print("Monthly limit saved successfully!")


def view_records(table, title):
    with connect_db() as con:
        rows = con.execute(
            "SELECT * FROM {}".format(table)
        ).fetchall()

    rows = sorted(
        rows,
        key=lambda x: normalize_date(x["date"]),
        reverse=True
    )

    print("\n========== {} ==========".format(title))

    if not rows:
        print("No records found.")
        return

    for row in rows:
        print(
            "ID:", row["id"],
            "| Date:", row["date"],
            "| Category:", row["category"],
            "| Amount:", money(row["amount"]),
            "| Description:", row["description"]
        )


def total_summary():
    with connect_db() as con:
        expense = con.execute(
            "SELECT COALESCE(SUM(amount),0) FROM expenses"
        ).fetchone()[0]

        income = con.execute(
            "SELECT COALESCE(SUM(amount),0) FROM incomes"
        ).fetchone()[0]

    print("\nTotal Income:", money(income))
    print("Total Expenses:", money(expense))
    print("Balance:", money(income - expense))


def edit_expense():
    view_records("expenses", "ALL EXPENSES")

    try:
        record_id = int(input("Edit panna Expense ID: "))
    except ValueError:
        print("Valid ID enter pannunga.")
        return

    with connect_db() as con:
        row = con.execute(
            "SELECT * FROM expenses WHERE id=?", (record_id,)
        ).fetchone()

    if row is None:
        print("Expense ID kidaikkala.")
        return

    print("New details enter pannunga:")

    entry_date = ask_date()
    category = input("New category: ").strip()

    if not category:
        print("Category empty-ah irukka koodathu.")
        return

    amount = ask_amount()
    description = input("New description: ").strip()

    with connect_db() as con:
        con.execute("""
            UPDATE expenses
            SET date=?, category=?, amount=?, description=?
            WHERE id=?
        """, (entry_date, category, amount, description, record_id))

    print("Expense updated successfully!")


def delete_expense():
    view_records("expenses", "ALL EXPENSES")

    try:
        record_id = int(input("Delete panna Expense ID: "))
    except ValueError:
        print("Valid ID enter pannunga.")
        return

    with connect_db() as con:
        row = con.execute(
            "SELECT id FROM expenses WHERE id=?", (record_id,)
        ).fetchone()

        if row is None:
            print("Expense ID kidaikkala.")
            return

        con.execute(
            "DELETE FROM expenses WHERE id=?", (record_id,)
        )

    print("Expense deleted successfully!")


# =====================================================
# DASHBOARD DATA
# =====================================================

def get_period(period):
    today = date.today()

    if period == "today":
        return today.isoformat(), today.isoformat()

    if period == "week":
        monday = today - timedelta(days=today.weekday())
        sunday = monday + timedelta(days=6)
        return monday.isoformat(), sunday.isoformat()

    if period == "month":
        start = today.replace(day=1)
        return start.isoformat(), today.isoformat()

    return None, None


def get_records(table, period="all"):
    start, end = get_period(period)

    with connect_db() as con:
        rows = con.execute(
            "SELECT * FROM {}".format(table)
        ).fetchall()

    result = []

    for row in rows:
        normalized = normalize_date(row["date"])

        if not normalized:
            continue

        if start and not (start <= normalized <= end):
            continue

        result.append(row)

    return result


def get_total(table, period):
    return sum(
        float(row["amount"])
        for row in get_records(table, period)
    )


def dashboard_data(period, selected_date=None):
    expenses = get_records("expenses", period)
    incomes = get_records("incomes", period)

    if selected_date:
        expenses = [
            x for x in expenses
            if normalize_date(x["date"]) == selected_date
        ]

        incomes = [
            x for x in incomes
            if normalize_date(x["date"]) == selected_date
        ]

    expense_total = sum(float(x["amount"]) for x in expenses)
    income_total = sum(float(x["amount"]) for x in incomes)

    categories = {}
    daily = {}
    transactions = []

    for x in expenses:
        entry_date = normalize_date(x["date"])
        category = x["category"]
        amount = float(x["amount"])

        categories[category] = categories.get(category, 0) + amount
        daily[entry_date] = daily.get(entry_date, 0) + amount

        transactions.append({
            "date": entry_date,
            "type": "Expense",
            "category": category,
            "amount": amount,
            "description": x["description"] or ""
        })

    for x in incomes:
        transactions.append({
            "date": normalize_date(x["date"]),
            "type": "Income",
            "category": x["category"],
            "amount": float(x["amount"]),
            "description": x["description"] or ""
        })

    transactions.sort(key=lambda x: x["date"], reverse=True)

    return expense_total, income_total, categories, daily, transactions


# =====================================================
# DASHBOARD HTML
# =====================================================

HTML = """
<!DOCTYPE html>
<html>
<head>
<title>Personal Expense Tracker</title>

<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="10">

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-datalabels@2"></script>

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Outfit:wght@500;600;700;800&display=swap" rel="stylesheet">

<style>

* {
    box-sizing: border-box;
}

html, body {
    width: 100%;
    height: 100%;
    margin: 0;
    overflow: hidden;
    background: #090817;
    color: #f5f1ff;
    font-family: 'Inter', Arial, sans-serif;
}

.layout {
    display: flex;
    width: 100%;
    height: 100vh;
    overflow: hidden;
}

/* SIDEBAR */

.sidebar {
    width: 205px;
    height: 100vh;
    background: #100d21;
    border-right: 1px solid #29213e;
    padding: 22px 14px;
    flex: 0 0 205px;
    overflow: hidden;
}

.logo {
    font-family: 'Outfit', sans-serif;
    font-size: 19px;
    font-weight: 800;
    letter-spacing: .3px;
    line-height: 1.4;
    margin-bottom: 30px;
    background: linear-gradient(100deg, #e6c5ff, #a879ff, #7c8cff);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.sidebar-label {
    color: #756c91;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
    margin: 15px 10px 9px;
}

.sidebar a {
    display: flex;
    align-items: center;
    gap: 12px;
    color: #aaa3c0;
    text-decoration: none;
    padding: 12px 11px;
    margin: 5px 0;
    border-radius: 10px;
    font-size: 12px;
    font-weight: 600;
    transition: .2s;
}

.sidebar a .menu-icon {
    width: 20px;
    text-align: center;
    font-size: 17px;
}

.sidebar a:hover,
.sidebar a.active {
    background: linear-gradient(100deg, #39245d, #282044);
    color: #ffffff;
    box-shadow: inset 3px 0 #b47aff;
}

/* MAIN */

.main {
    flex: 1;
    min-width: 0;
    height: 100vh;
    padding: 15px 18px;
    display: grid;
    grid-template-rows: auto auto minmax(0, 1.12fr) minmax(0, .88fr);
    gap: 11px;
    overflow: hidden;
}

.header {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

h1 {
    margin: 0;
    font-family: 'Outfit', sans-serif;
    font-size: 27px;
    font-weight: 800;
    letter-spacing: .3px;
    background: linear-gradient(100deg, #ffffff, #d6b5ff, #9c83ff);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.muted {
    color: #928ba9;
    font-size: 11px;
}

.header p {
    margin: 5px 0 0;
}

/* DROPDOWNS */

select {
    background: #211a38;
    color: #e8ddff;
    padding: 7px 9px;
    border: 1px solid #493663;
    border-radius: 8px;
    outline: none;
    font-size: 11px;
    cursor: pointer;
}

/* SUMMARY CARDS */

.cards {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 11px;
    min-height: 0;
}

.card, .panel {
    background: linear-gradient(145deg, #19142e, #141126);
    border: 1px solid #302747;
    border-radius: 14px;
    padding: 12px;
    min-width: 0;
    min-height: 0;
    box-shadow: 0 5px 18px rgba(0,0,0,.15);
}

.card-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 5px;
}

.card small {
    color: #aaa2c1;
    font-size: 11px;
    font-weight: 600;
}

.card strong {
    display: block;
    font-family: 'Outfit', sans-serif;
    font-size: 22px;
    margin: 10px 0 5px;
    overflow-wrap: anywhere;
}

.purple { color: #d3a3ff; }
.green { color: #65dfad; }
.red { color: #ff819e; }

/* PANEL GRID */

.middle {
    display: grid;
    grid-template-columns: 1.15fr 1.55fr 1fr;
    gap: 11px;
    min-height: 0;
}

.bottom {
    display: grid;
    grid-template-columns: 1.1fr 1.2fr 1.45fr;
    gap: 11px;
    min-height: 0;
}

.panel {
    overflow: auto;
    scrollbar-width: thin;
    scrollbar-color: #655080 #19142e;
}

.panel h3 {
    font-family: 'Outfit', sans-serif;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: .2px;
    margin: 0 0 9px;
    color: #eee5ff;
}

.panel-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    margin-bottom: 7px;
}

.panel-head h3 {
    margin: 0;
}

.chart {
    height: clamp(95px, 17vh, 145px);
    position: relative;
}

.middle .panel:nth-child(2) .chart {
    height: clamp(125px, 22vh, 185px);
}

/* CATEGORY DONUT */

.category-donut {
    height: 125px;
    max-width: 210px;
    margin: 0 auto 8px;
    position: relative;
}

.category-list {
    max-height: 90px;
    overflow-y: auto;
    padding-right: 5px;
    scrollbar-width: thin;
    scrollbar-color: #8b5cf6 #19142e;
}

.category-list.expanded {
    max-height: 220px;
}

.category-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 7px 2px;
    border-bottom: 1px solid #302747;
    font-size: 10px;
}

.category-name {
    display: flex;
    align-items: center;
    gap: 7px;
    min-width: 0;
    overflow-wrap: anywhere;
    color: #d5cde8;
}

.category-dot {
    width: 8px;
    height: 8px;
    flex: 0 0 8px;
    border-radius: 50%;
}

.category-item b {
    color: #eee5ff;
    white-space: nowrap;
}

.more-button {
    display: block;
    width: 100%;
    border: 0;
    background: transparent;
    color: #c49aff;
    font-size: 11px;
    font-weight: 700;
    padding: 9px;
    cursor: pointer;
    border-radius: 7px;
}

.more-button:hover {
    background: #302044;
}

/* OTHER LISTS */

.legend-item {
    display: flex;
    justify-content: space-between;
    gap: 7px;
    font-size: 10px;
    padding: 4px 0;
    border-bottom: 1px solid #302747;
}

.legend-left {
    display: flex;
    align-items: center;
    gap: 6px;
}

.dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
    flex: 0 0 8px;
}

.item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 7px;
    padding: 7px 0;
    border-bottom: 1px solid #302747;
    font-size: 10px;
}

.item:last-child {
    border: 0;
}

.item .muted {
    font-size: 9px;
}

.item b {
    white-space: nowrap;
}

/* CALENDAR */

.calendar {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 3px;
    text-align: center;
    font-size: 10px;
}

.calendar div {
    padding: 5px 0;
    color: #bdb3d5;
}

.calendar-day {
    display: block;
    width: 100%;
    min-height: 29px;
    padding: 5px 0;
    color: #ccc3df;
    background: transparent;
    border: 0;
    border-radius: 6px;
    font: inherit;
    font-size: 10px;
    text-align: center;
    cursor: pointer;
    pointer-events: auto;
    touch-action: manipulation;
    position: relative;
    z-index: 2;
}

.calendar-day:hover,
.calendar-day:focus-visible {
    background: #51406e;
    color: white;
    outline: 1px solid #a855f7;
}

.calendar-day.today {
    background: #39235d;
    color: white;
}

.calendar-day.selected {
    background: #913bd0;
    color: white;
    font-weight: bold;
}

.empty {
    color: #aaa4c5;
    font-size: 11px;
}

/* RESPONSIVE */

@media(max-height:760px) {
    .main {
        padding: 10px 13px;
        gap: 8px;
    }

    .logo {
        margin-bottom: 15px;
    }

    .sidebar {
        padding: 15px 11px;
    }

    .sidebar a {
        padding: 9px;
        margin: 4px 0;
    }

    h1 {
        font-size: 22px;
    }

    .card, .panel {
        padding: 9px;
    }

    .card strong {
        font-size: 18px;
        margin: 7px 0 3px;
    }

    .chart {
        height: 105px;
    }

    .middle .panel:nth-child(2) .chart {
        height: 125px;
    }

    .category-donut {
        height: 105px;
    }

    .item {
        padding: 5px 0;
    }
}

@media(max-width:1000px) {
    .sidebar {
        width: 165px;
        flex-basis: 165px;
    }

    .main {
        padding: 10px;
        gap: 8px;
    }

    .cards {
        gap: 7px;
    }

    .middle {
        grid-template-columns: 1fr 1.2fr 1fr;
        gap: 7px;
    }

    .bottom {
        grid-template-columns: 1fr 1.1fr 1.25fr;
        gap: 7px;
    }

    .card, .panel {
        padding: 8px;
    }

    .card strong {
        font-size: 17px;
    }

    select {
        max-width: 95px;
        padding: 5px;
        font-size: 10px;
    }
}

@media(max-width:760px) {
    html, body {
        height: auto;
        min-height: 100%;
        overflow: auto;
    }

    .layout {
        display: block;
        height: auto;
        overflow: visible;
    }

    .sidebar {
        width: 100%;
        height: auto;
        padding: 12px;
        overflow: visible;
    }

    .sidebar a {
        display: inline-flex;
        padding: 8px;
    }

    .main {
        width: 100%;
        height: auto;
        min-height: 100vh;
        display: block;
        overflow: visible;
        padding: 12px;
    }

    .header, .cards, .middle, .bottom {
        margin-bottom: 12px;
    }

    .cards, .middle, .bottom {
        grid-template-columns: 1fr;
    }

    .card, .panel {
        min-height: 150px;
        margin-bottom: 10px;
    }

    .chart, .middle .panel:nth-child(2) .chart {
        height: 180px;
    }

    .category-donut {
        height: 150px;
    }
}

</style>
</head>

<body>

<div class="layout">

<!-- SIDEBAR -->

<aside class="sidebar">

    <div class="logo">◈ Personal<br>Expense Tracker</div>

    <div class="sidebar-label">MAIN MENU</div>

    <a class="active" href="/">
        <span class="menu-icon">▦</span> Dashboard
    </a>

    <a href="#all">
        <span class="menu-icon">◷</span> All Expenses
    </a>

    <a href="#analytics">
        <span class="menu-icon">⌁</span> Analytics
    </a>

    <a href="#categories">
        <span class="menu-icon">◉</span> Categories
    </a>

    <a href="#statistics">
        <span class="menu-icon">▥</span> Statistics
    </a>

    <a href="#recent">
        <span class="menu-icon">⇄</span> Transactions
    </a>

    <p class="muted">Terminal-la entries add pannunga.</p>

</aside>


<main class="main">

<!-- HEADER -->

<div class="header">
    <div>
        <h1>Personal Expense Tracker</h1>
        <p class="muted">Dashboard · Your personal finance overview</p>
    </div>
</div>


<!-- SUMMARY CARDS -->

<div class="cards">

    <div class="card">
        <div class="card-top">
            <small>Total Balance</small>

            <form>
                <input type="hidden" name="income_period" value="{{income_period}}">
                <input type="hidden" name="expense_period" value="{{expense_period}}">
                <input type="hidden" name="all_period" value="{{all_period}}">

                <select name="balance_period" onchange="this.form.submit()">
                    <option value="month" {{'selected' if balance_period=='month' else ''}}>This Month</option>
                    <option value="week" {{'selected' if balance_period=='week' else ''}}>This Week</option>
                    <option value="today" {{'selected' if balance_period=='today' else ''}}>Today</option>
                    <option value="all" {{'selected' if balance_period=='all' else ''}}>All Time</option>
                </select>
            </form>
        </div>

        <strong>{{balance}}</strong>
        <span class="muted">Income - Expenses</span>
    </div>


    <div class="card">
        <div class="card-top">
            <small>Income</small>

            <form>
                <input type="hidden" name="balance_period" value="{{balance_period}}">
                <input type="hidden" name="expense_period" value="{{expense_period}}">
                <input type="hidden" name="all_period" value="{{all_period}}">

                <select name="income_period" onchange="this.form.submit()">
                    <option value="week" {{'selected' if income_period=='week' else ''}}>This Week</option>
                    <option value="month" {{'selected' if income_period=='month' else ''}}>This Month</option>
                    <option value="today" {{'selected' if income_period=='today' else ''}}>Today</option>
                    <option value="all" {{'selected' if income_period=='all' else ''}}>All Time</option>
                </select>
            </form>
        </div>

        <strong class="green">{{income}}</strong>
        <span class="muted">Selected period income</span>
    </div>


    <div class="card">
        <div class="card-top">
            <small>Expenses</small>

            <form>
                <input type="hidden" name="balance_period" value="{{balance_period}}">
                <input type="hidden" name="income_period" value="{{income_period}}">
                <input type="hidden" name="all_period" value="{{all_period}}">

                <select name="expense_period" onchange="this.form.submit()">
                    <option value="week" {{'selected' if expense_period=='week' else ''}}>This Week</option>
                    <option value="month" {{'selected' if expense_period=='month' else ''}}>This Month</option>
                    <option value="today" {{'selected' if expense_period=='today' else ''}}>Today</option>
                    <option value="all" {{'selected' if expense_period=='all' else ''}}>All Time</option>
                </select>
            </form>
        </div>

        <strong class="red">{{expenses}}</strong>
        <span class="muted">Selected period expenses</span>
    </div>


    <div class="card">
        <div class="card-top">
            <small>Monthly Limit</small>
        </div>

        <strong class="purple">{{limit}}</strong>
        <span class="muted">Current month limit</span>
    </div>

</div>


<!-- MIDDLE SECTION -->

<div class="middle">

    <!-- ALL EXPENSES -->

    <div class="panel" id="all">

        <div class="panel-head">
            <h3>All Expenses</h3>

            <form>
                <input type="hidden" name="balance_period" value="{{balance_period}}">
                <input type="hidden" name="income_period" value="{{income_period}}">
                <input type="hidden" name="expense_period" value="{{expense_period}}">

                <select name="all_period" onchange="this.form.submit()">
                    <option value="week" {{'selected' if all_period=='week' else ''}}>This Week</option>
                    <option value="month" {{'selected' if all_period=='month' else ''}}>This Month</option>
                    <option value="today" {{'selected' if all_period=='today' else ''}}>Today</option>
                    <option value="all" {{'selected' if all_period=='all' else ''}}>All Time</option>
                </select>
            </form>
        </div>

        <div class="chart">
            <canvas id="donut"></canvas>
        </div>

        <div>
            {% for item in category_details %}
            <div class="legend-item">
                <span class="legend-left">
                    <span class="dot" style="background:{{item.color}}"></span>
                    {{item.name}}
                </span>
                <b>{{item.percent}}%</b>
            </div>
            {% else %}
            <p class="empty">No expenses found.</p>
            {% endfor %}
        </div>

    </div>


    <!-- ANALYTICS -->

    <div class="panel" id="analytics">
        <h3>Analytics</h3>
        <div class="chart">
            <canvas id="line"></canvas>
        </div>
    </div>


    <!-- CALENDAR -->

    <div class="panel">

        <h3>Calendar</h3>
        <p class="muted">{{month_name}}</p>

        <div class="calendar">

            {% for d in weekdays %}
            <div><b>{{d}}</b></div>
            {% endfor %}

            {% for b in blanks %}
            <div></div>
            {% endfor %}

            {% for d in month_days %}
            <button
                type="button"
                class="calendar-day
                {% if d == today_day %}today{% endif %}
                {% if selected_date == '%04d-%02d-%02d'|format(calendar_year,calendar_month,d) %}selected{% endif %}"
                onclick="selectCalendarDate('{{'%04d-%02d-%02d'|format(calendar_year,calendar_month,d)}}')"
                aria-label="Select {{d}} {{month_name}}">
                {{d}}
            </button>
            {% endfor %}

        </div>

        {% if selected_date %}
        <p class="muted">
            Selected date: {{selected_date}}

            <a href="{{url_for('dashboard',
            balance_period=balance_period,
            income_period=income_period,
            expense_period=expense_period,
            all_period=all_period)}}"
            style="color:#d7a5ff;">
                Clear date
            </a>
        </p>
        {% else %}
        <p class="muted">Click any date to view its transactions.</p>
        {% endif %}

    </div>

</div>


<!-- BOTTOM SECTION -->

<div class="bottom">


    <!-- CATEGORIES DONUT -->

    <div class="panel" id="categories">

        <h3>Categories Overview</h3>

        <div class="category-donut">
            <canvas id="categoryDonut"></canvas>
        </div>

        <div class="category-list" id="categoryList">

            {% for item in category_details %}
            <div class="category-item">

                <span class="category-name">
                    <span class="category-dot" style="background:{{item.color}}"></span>
                    {{item.name}}
                </span>

                <b>{{item.amount}}</b>

            </div>
            {% else %}
            <p class="empty">No categories found.</p>
            {% endfor %}

        </div>

        {% if category_details|length > 3 %}
        <button class="more-button" id="categoryMore" onclick="toggleCategories()">
            ••• View More
        </button>
        {% endif %}

    </div>


    <!-- STATISTICS -->

    <div class="panel" id="statistics">
        <h3>Statistics</h3>

        <div class="chart">
            <canvas id="bar"></canvas>
        </div>
    </div>


    <!-- RECENT TRANSACTIONS -->

    <div class="panel" id="recent">

        <h3>Recent Transactions</h3>

        {% for x in recent %}
        <div class="item">

            <span>
                {{x.category}}<br>
                <span class="muted">{{x.date}} - {{x.description}}</span>
            </span>

            <b class="{{'green' if x.type=='Income' else 'red'}}">
                {{'+' if x.type=='Income' else '-'}}₹{{'%.2f'|format(x.amount)}}
            </b>

        </div>

        {% else %}
        <p class="empty">No transactions yet.</p>
        {% endfor %}

    </div>

</div>

</main>
</div>


<!-- JAVASCRIPT -->

<script>

function selectCalendarDate(day) {
    const params = new URLSearchParams(window.location.search);
    params.set('selected_date', day);

    window.location.href =
        window.location.pathname + '?' + params.toString();
}


// CATEGORY MORE BUTTON

function toggleCategories() {

    const list = document.getElementById("categoryList");
    const button = document.getElementById("categoryMore");

    list.classList.toggle("expanded");

    if (list.classList.contains("expanded")) {
        button.innerHTML = "••• Show Less";
    } else {
        button.innerHTML = "••• View More";
    }
}


// CHARTS

(function() {

    if (!window.Chart) {
        document.querySelectorAll('.chart, .category-donut').forEach(function(el) {
            el.innerHTML =
                '<p class="empty">Chart library load aagala. Internet connection check pannunga.</p>';
        });
        return;
    }

    if (window.ChartDataLabels) {
        Chart.register(ChartDataLabels);
    }

    const labels = {{chart_labels|safe}};
    const values = {{chart_values|safe}};
    const cats = {{cat_labels|safe}};
    const catValues = {{cat_values|safe}};

    const colors = [
        '#a855f7',
        '#d946ef',
        '#7c3aed',
        '#ec4899',
        '#8b5cf6',
        '#6366f1',
        '#06b6d4',
        '#f59e0b',
        '#10b981',
        '#f97316',
        '#14b8a6',
        '#e879f9',
        '#818cf8',
        '#fb7185'
    ];

    const common = {
        responsive: true,
        maintainAspectRatio: false
    };


    // ALL EXPENSES DONUT

    new Chart(document.getElementById('donut'), {
        type: 'doughnut',

        data: {
            labels: cats,
            datasets: [{
                data: catValues,
                backgroundColor: colors,
                borderWidth: 2,
                borderColor: '#19142f'
            }]
        },

        options: {
            ...common,
            cutout: '58%',

            plugins: {
                legend: {
                    display: false
                },

                datalabels: {
                    color: '#ffffff',
                    font: {
                        weight: 'bold',
                        size: 10
                    },

                    formatter: function(value, context) {
                        const total =
                            context.dataset.data.reduce((a, b) => a + b, 0);

                        if (!total) return '';

                        return ((value / total) * 100).toFixed(1) + '%';
                    }
                }
            }
        }
    });


    // CATEGORY DONUT

    new Chart(document.getElementById('categoryDonut'), {
        type: 'doughnut',

        data: {
            labels: cats,

            datasets: [{
                data: catValues,
                backgroundColor: colors,
                borderWidth: 3,
                borderColor: '#19142f',
                hoverOffset: 7
            }]
        },

        options: {
            ...common,
            cutout: '68%',

            plugins: {
                legend: {
                    display: false
                },

                datalabels: {
                    color: '#ffffff',
                    font: {
                        weight: 'bold',
                        size: 10
                    },

                    formatter: function(value, context) {
                        const total =
                            context.dataset.data.reduce((a, b) => a + b, 0);

                        if (!total) return '';

                        return ((value / total) * 100).toFixed(0) + '%';
                    }
                }
            }
        }
    });


    // ANALYTICS LINE CHART

    new Chart(document.getElementById('line'), {
        type: 'line',

        data: {
            labels: labels,

            datasets: [{
                label: 'Expenses',
                data: values,
                borderColor: '#c084fc',
                backgroundColor: 'rgba(168,85,247,.2)',
                fill: true,
                tension: .4,
                pointBackgroundColor: '#e9d5ff',
                pointRadius: 3
            }]
        },

        options: {
            ...common,

            plugins: {
                legend: {
                    labels: {
                        color: '#ffffff'
                    }
                }
            },

            scales: {
                x: {
                    ticks: {
                        color: '#c7bfdf'
                    },
                    grid: {
                        color: 'rgba(255,255,255,.04)'
                    }
                },

                y: {
                    beginAtZero: true,
                    ticks: {
                        color: '#c7bfdf'
                    },
                    grid: {
                        color: 'rgba(255,255,255,.06)'
                    }
                }
            }
        }
    });


    // STATISTICS BAR CHART

    new Chart(document.getElementById('bar'), {
        type: 'bar',

        data: {
            labels: cats,

            datasets: [{
                label: 'Amount',
                data: catValues,
                backgroundColor: colors,
                borderRadius: 6
            }]
        },

        options: {
            ...common,

            plugins: {
                legend: {
                    display: false
                }
            },

            scales: {
                x: {
                    ticks: {
                        color: '#c7bfdf'
                    },
                    grid: {
                        display: false
                    }
                },

                y: {
                    beginAtZero: true,
                    ticks: {
                        color: '#c7bfdf'
                    },
                    grid: {
                        color: 'rgba(255,255,255,.06)'
                    }
                }
            }
        }
    });

})();

</script>

</body>
</html>
"""


# =====================================================
# DASHBOARD ROUTE
# =====================================================

@app.route("/")
def dashboard():

    allowed = ("all", "today", "week", "month")

    balance_period = request.args.get("balance_period", "month")
    income_period = request.args.get("income_period", "week")
    expense_period = request.args.get("expense_period", "week")
    all_period = request.args.get("all_period", "all")

    if balance_period not in allowed:
        balance_period = "month"

    if income_period not in allowed:
        income_period = "week"

    if expense_period not in allowed:
        expense_period = "week"

    if all_period not in allowed:
        all_period = "all"

    selected_date = normalize_date(
        request.args.get("selected_date", "")
    )

    if not selected_date:
        selected_date = None

    balance_income = get_total("incomes", balance_period)
    balance_expense = get_total("expenses", balance_period)

    income_total = get_total("incomes", income_period)
    expense_total = get_total("expenses", expense_period)

    with connect_db() as con:
        limit_row = con.execute(
            "SELECT amount FROM monthly_limits WHERE month=?",
            (date.today().strftime("%Y-%m"),)
        ).fetchone()

    monthly_limit = float(limit_row["amount"]) if limit_row else 0

    chart_expense, chart_income, categories, daily, chart_transactions = (
        dashboard_data(all_period, selected_date)
    )

    category_list = sorted(
        categories.items(),
        key=lambda x: x[1],
        reverse=True
    )

    total_category_amount = sum(categories.values())

    palette = [
        "#a855f7",
        "#d946ef",
        "#7c3aed",
        "#ec4899",
        "#8b5cf6",
        "#6366f1",
        "#06b6d4",
        "#f59e0b",
        "#10b981",
        "#f97316",
        "#14b8a6",
        "#e879f9",
        "#818cf8",
        "#fb7185"
    ]

    category_details = []

    for index, (name, amount) in enumerate(category_list):

        percent = (
            amount / total_category_amount * 100
            if total_category_amount else 0
        )

        category_details.append({
            "name": name,
            "amount": money(amount),
            "percent": round(percent, 1),
            "color": palette[index % len(palette)]
        })

    labels = sorted(daily)
    values = [daily[x] for x in labels]

    transactions = chart_transactions

    today = date.today()
    first_weekday = date(today.year, today.month, 1).weekday()
    days = calendar.monthrange(today.year, today.month)[1]

    return render_template_string(
        HTML,

        balance=money(balance_income - balance_expense),
        income=money(income_total),
        expenses=money(expense_total),
        limit=money(monthly_limit),

        balance_period=balance_period,
        income_period=income_period,
        expense_period=expense_period,
        all_period=all_period,

        category_details=category_details,

        recent=transactions[:7],

        chart_labels=json.dumps(labels),
        chart_values=json.dumps(values),

        cat_labels=json.dumps([x[0] for x in category_list]),
        cat_values=json.dumps([x[1] for x in category_list]),

        month_name=today.strftime("%B %Y"),
        weekdays=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        blanks=range(first_weekday),
        month_days=range(1, days + 1),
        today_day=today.day,

        selected_date=selected_date,
        calendar_year=today.year,
        calendar_month=today.month
    )


# =====================================================
# QUIET SERVER
# =====================================================

class QuietRequestHandler(WSGIRequestHandler):

    def log(self, type, message, *args):
        pass


def open_dashboard():
    global server_started

    if not server_started:

        server = make_server(
            "127.0.0.1",
            5000,
            app,
            request_handler=QuietRequestHandler
        )

        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True
        )

        thread.start()
        server_started = True

    webbrowser.open("http://127.0.0.1:5000")

    print("Dashboard browser-la open aagum.")
    print("Dashboard 10 seconds-ku once update aagum.")


# =====================================================
# TERMINAL MENU
# =====================================================

def terminal_menu():

    while True:

        print("\n========== PERSONAL EXPENSE TRACKER ==========")
        print("1. Add Expense")
        print("2. Add Income")
        print("3. Set Monthly Limit")
        print("4. View All Expenses")
        print("5. View All Income")
        print("6. Total Summary")
        print("7. Edit Expense")
        print("8. Delete Expense")
        print("9. Open Dashboard")
        print("10. Exit")

        choice = input("\nEnter your choice: ").strip()

        if choice == "1":
            add_entry("expenses", "Expense")

        elif choice == "2":
            add_entry("incomes", "Income")

        elif choice == "3":
            set_limit()

        elif choice == "4":
            view_records("expenses", "ALL EXPENSES")

        elif choice == "5":
            view_records("incomes", "ALL INCOME")

        elif choice == "6":
            total_summary()

        elif choice == "7":
            edit_expense()

        elif choice == "8":
            delete_expense()

        elif choice == "9":
            open_dashboard()

        elif choice == "10":
            print("Program closed. Saved data remains in database.")
            break

        else:
            print("Invalid choice. 1 to 10 select pannunga.")


# =====================================================
# MAIN PROGRAM
# =====================================================

if __name__ == "__main__":

    create_tables()

    print("Database:", DB)
    print("Ella entries-um Terminal-la enter pannunga.")

    open_dashboard()

    terminal_menu()