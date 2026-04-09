import streamlit as st
import pandas as pd
import datetime
import plotly.express as px
import sqlite3

# --- CONFIG ---
st.set_page_config(page_title="Smart Expense Tracker", layout="wide", page_icon="💰")

CATEGORIES = ["Food", "Travel", "Bills", "Shopping", "Entertainment", "Health", "Other"]
CATEGORY_ICONS = {
    "Food": "🍔", "Travel": "✈️", "Bills": "🧾",
    "Shopping": "🛍️", "Entertainment": "🎬", "Health": "💊", "Other": "📦"
}

# --- DATABASE CONNECTION ---
# Using a singleton pattern to keep the connection alive properly
@st.cache_resource
def get_connection():
    return sqlite3.connect("expenses.db", check_same_thread=False)

conn = get_connection()
cursor = conn.cursor()

# Initialize Tables
cursor.execute("""
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    amount REAL,
    category TEXT,
    date TEXT,
    note TEXT
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS budgets (
    category TEXT PRIMARY KEY,
    budget REAL
)
""")
conn.commit()

# --- DATA FUNCTIONS ---
def load_data():
    df = pd.read_sql_query("SELECT * FROM expenses", conn)
    if not df.empty:
        # Convert date string to datetime objects
        df["Date"] = pd.to_datetime(df["date"])
        # Rename for internal consistency
        df = df.rename(columns={
            "id": "ID",
            "amount": "Amount",
            "category": "Category",
            "note": "Note"
        })
    return df

def load_budgets():
    df = pd.read_sql_query("SELECT * FROM budgets", conn)
    if df.empty:
        return {cat: 0.0 for cat in CATEGORIES}
    return dict(zip(df["category"], df["budget"]))

def save_budget(category, amount):
    cursor.execute("""
    INSERT INTO budgets (category, budget)
    VALUES (?, ?)
    ON CONFLICT(category) DO UPDATE SET budget=excluded.budget
    """, (category, amount))
    conn.commit()

# --- LOAD INITIAL STATE ---
df = load_data()
budgets = load_budgets()

# ─────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────
st.sidebar.title("💰 Expense Tracker")
tab_add, tab_budget = st.sidebar.tabs(["➕ Add Expense", "🎯 Set Budgets"])

with tab_add:
    with st.form("expense_form", clear_on_submit=True):
        amount = st.number_input("Amount (₹)", min_value=0.0, step=10.0, format="%.2f")
        category = st.selectbox("Category", CATEGORIES, 
                                format_func=lambda c: f"{CATEGORY_ICONS[c]} {c}")
        date_val = st.date_input("Date", datetime.date.today())
        note = st.text_input("Note (Optional)")
        submitted = st.form_submit_button("Add Expense", use_container_width=True)

    if submitted:
        if amount <= 0:
            st.sidebar.error("Please enter an amount greater than 0.")
        else:
            cursor.execute(
                "INSERT INTO expenses (amount, category, date, note) VALUES (?, ?, ?, ?)",
                (amount, category, str(date_val), note)
            )
            conn.commit()
            st.sidebar.success(f"Added ₹{amount:,.2f}!")
            st.rerun()

with tab_budget:
    st.write("Monthly Targets")
    with st.form("budget_form"):
        updated_budgets = {}
        for cat in CATEGORIES:
            updated_budgets[cat] = st.number_input(
                f"{CATEGORY_ICONS[cat]} {cat}",
                min_value=0.0,
                value=float(budgets.get(cat, 0.0))
            )
        if st.form_submit_button("Save Budgets"):
            for cat, val in updated_budgets.items():
                save_budget(cat, val)
            st.success("Budgets updated!")
            st.rerun()

# ─────────────────────────────────────────────
# MAIN DASHBOARD
# ─────────────────────────────────────────────
st.title("💰 Smart Expense Tracker")

if df.empty:
    st.info("No expenses found. Start by adding one in the sidebar!")
else:
    # --- FILTERS ---
    with st.expander("🔍 Filter & Search", expanded=False):
        c1, c2, c3 = st.columns(3)
        with c1:
            # Handle date range safely
            today = datetime.date.today()
            start_of_month = today.replace(day=1)
            date_range = st.date_input("Date Range", (start_of_month, today))
        with c2:
            cat_filter = st.multiselect("Filter Categories", CATEGORIES, default=CATEGORIES)
        with c3:
            search = st.text_input("Search Notes")

    # Applying Filters
    fdf = df.copy()
    
    # Check if range is complete (start and end selected)
    if isinstance(date_range, tuple) and len(date_range) == 2:
        fdf = fdf[(fdf["Date"].dt.date >= date_range[0]) & (fdf["Date"].dt.date <= date_range[1])]
    
    if cat_filter:
        fdf = fdf[fdf["Category"].isin(cat_filter)]
    
    if search:
        fdf = fdf[fdf["Note"].str.contains(search, case=False, na=False)]

    if fdf.empty:
        st.warning("No data matches your filters.")
    else:
        # --- SUMMARY METRICS ---
        st.subheader("📊 Summary")
        m1, m2, m3, m4 = st.columns(4)
        total_amt = fdf["Amount"].sum()
        m1.metric("Total Spent", f"₹{total_amt:,.2f}")
        m2.metric("Transactions", len(fdf))
        m3.metric("Average", f"₹{total_amt/len(fdf):,.2f}")
        
        top_cat_name = fdf.groupby("Category")["Amount"].sum().idxmax()
        m4.metric("Top Category", f"{CATEGORY_ICONS.get(top_cat_name, '')} {top_cat_name}")

        # --- VISUALS ---
        col1, col2 = st.columns(2)
        with col1:
            fig_pie = px.pie(fdf, values="Amount", names="Category", 
                             color_discrete_sequence=px.colors.qualitative.Pastel,
                             title="Spending by Category")
            st.plotly_chart(fig_pie, use_container_width=True)
        
        with col2:
            timeline = fdf.groupby("Date")["Amount"].sum().reset_index()
            fig_line = px.line(timeline, x="Date", y="Amount", title="Daily Spending Trend")
            st.plotly_chart(fig_line, use_container_width=True)

        # --- DATA TABLE ---
        st.subheader("🗂️ Transaction History")
        display_df = fdf.sort_values("Date", ascending=False).copy()
        display_df["Date"] = display_df["Date"].dt.strftime("%Y-%m-%d")
        st.dataframe(display_df[["Date", "Category", "Amount", "Note"]], use_container_width=True)

        # --- DELETE FUNCTION ---
        with st.expander("🗑️ Delete an Entry"):
            delete_id = st.selectbox("Select ID to delete", fdf["ID"].values)
            if st.button("Confirm Delete"):
                cursor.execute("DELETE FROM expenses WHERE id=?", (int(delete_id),))
                conn.commit()
                st.success(f"Entry {delete_id} deleted.")
                st.rerun()

        # --- BUDGET TRACKING ---
        st.subheader("💡 Budget vs Actual")
        cat_spending = fdf.groupby("Category")["Amount"].sum().to_dict()
        
        for cat in CATEGORIES:
            spent = cat_spending.get(cat, 0)
            budget = budgets.get(cat, 0)
            if budget > 0:
                progress = min(spent / budget, 1.0)
                col_a, col_b = st.columns([1, 4])
                col_a.write(f"{CATEGORY_ICONS[cat]} {cat}")
                
                # Color code the bar
                bar_color = "green" if progress < 0.8 else "orange" if progress < 1.0 else "red"
                col_b.progress(progress)
                if spent > budget:
                    st.caption(f"⚠️ Over budget by ₹{spent-budget:,.2f}!")