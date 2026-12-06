import streamlit as st
import sqlite3
import re
from datetime import date, datetime
from difflib import SequenceMatcher

# -------------------------------
# PAGE CONFIGURATION
# -------------------------------
st.set_page_config(
    page_title="Campus Lost & Found",
    page_icon="🔎",
    layout="centered"
)

DB_NAME = "lost_found.db"

# -------------------------------
# DATABASE
# -------------------------------
def connect_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_type TEXT NOT NULL,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            colour TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            report_date TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def get_reports():
    conn = connect_db()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM reports ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


# -------------------------------
# TEXT SIMILARITY
# -------------------------------
def normalize(text):
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def similarity(text1, text2):
    a = normalize(text1)
    b = normalize(text2)

    if not a or not b:
        return 0.0

    # Compare individual words
    words_a = set(a.split())
    words_b = set(b.split())

    overlap = len(words_a & words_b) / len(words_a | words_b)

    # Also compare the complete text
    sequence_score = SequenceMatcher(
        None, a, b
    ).ratio()

    return max(overlap, sequence_score)


def colour_similarity(colour1, colour2):
    a = normalize(colour1)
    b = normalize(colour2)

    if a == b:
        return 1.0

    # Treat common colour descriptions as similar
    dark_colours = {"black", "grey", "gray", "charcoal"}

    if a in dark_colours and b in dark_colours:
        return 0.5

    return similarity(a, b)


# -------------------------------
# MATCHING ALGORITHM
# -------------------------------
def calculate_match(lost, found):
    score = 0
    reasons = []

    # 1. Category: 30 points
    if lost["category"] == found["category"]:
        score += 30
        reasons.append("Same item category")

    # 2. Colour: 20 points
    colour_score = colour_similarity(
        lost["colour"], found["colour"]
    )

    if colour_score >= 0.5:
        points = round(20 * colour_score)
        score += points
        reasons.append("Similar colour")

    # 3. Description: 25 points
    desc_score = similarity(
        lost["description"], found["description"]
    )

    if desc_score >= 0.15:
        points = round(25 * desc_score)
        score += points
        reasons.append("Similar description")

    # 4. Location: 15 points
    location_score = similarity(
        lost["location"], found["location"]
    )

    if location_score >= 0.15:
        points = round(15 * location_score)
        score += points
        reasons.append("Similar location")

    # 5. Date: 10 points
    lost_date = date.fromisoformat(lost["report_date"])
    found_date = date.fromisoformat(found["report_date"])

    days_apart = abs((lost_date - found_date).days)

    if days_apart <= 1:
        score += 10
        reasons.append("Dates within 1 day")
    elif days_apart <= 3:
        score += 7
        reasons.append("Dates within 3 days")
    elif days_apart <= 7:
        score += 4
        reasons.append("Dates within 7 days")

    return min(score, 100), reasons


# -------------------------------
# APPLICATION HEADER
# -------------------------------
st.title("🔎 Campus Lost & Found")
st.write(
    "Lost something on campus? Found an item? "
    "Submit a report and let our matcher find possible matches."
)

# Initialize database
connect_db()

# -------------------------------
# REPORT SUBMISSION FORM
# -------------------------------
st.header("Submit an Item Report")

with st.form("report_form", clear_on_submit=True):
    report_type = st.radio(
        "Report type",
        ["Lost", "Found"],
        horizontal=True
    )

    item_name = st.text_input(
        "Item name",
        placeholder="e.g. Scientific calculator"
    )

    category = st.selectbox(
        "Item category",
        [
            "Electronics",
            "Stationery",
            "Books",
            "ID Card",
            "Water Bottle",
            "Clothing",
            "Accessories",
            "Other"
        ]
    )

    colour = st.text_input(
        "Colour",
        placeholder="e.g. Black"
    )

    description = st.text_area(
        "Description",
        placeholder="Describe the item and its unique features"
    )

    location = st.text_input(
        "Location",
        placeholder="e.g. Near Physics Laboratory"
    )

    report_date = st.date_input(
        "Date lost or found",
        value=date.today(),
        max_value=date.today()
    )

    submitted = st.form_submit_button(
        "Submit Report",
        type="primary",
        use_container_width=True
    )

    if submitted:
        if not all([
            item_name.strip(),
            colour.strip(),
            description.strip(),
            location.strip()
        ]):
            st.error("Please fill in all the fields.")
        else:
            conn = connect_db()
            conn.execute("""
                INSERT INTO reports (
                    report_type, item_name, category,
                    colour, description, location, report_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                report_type,
                item_name.strip(),
                category,
                colour.strip(),
                description.strip(),
                location.strip(),
                report_date.isoformat()
            ))
            conn.commit()
            conn.close()

            st.success("Report submitted successfully!")
            st.rerun()


# -------------------------------
# FIND POTENTIAL MATCHES
# -------------------------------
st.divider()
st.header("🎯 Potential Matches")

reports = get_reports()

lost_reports = [
    r for r in reports if r["report_type"] == "Lost"
]

found_reports = [
    r for r in reports if r["report_type"] == "Found"
]

matches = []

for lost in lost_reports:
    for found in found_reports:
        score, reasons = calculate_match(lost, found)

        if score >= 35:
            matches.append({
                "score": score,
                "lost": lost,
                "found": found,
                "reasons": reasons
            })

matches.sort(
    key=lambda match: match["score"],
    reverse=True
)

if not matches:
    st.info(
        "No potential matches found yet. "
        "Submit more reports to help the system compare items."
    )
else:
    for match in matches:
        lost = match["lost"]
        found = match["found"]

        with st.container(border=True):
            st.subheader(
                f"Match score: {match['score']}/100"
            )

            st.progress(match["score"] / 100)

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**🔴 Lost Item**")
                st.write(lost["item_name"])
                st.caption(
                    f"Colour: {lost['colour']}"
                )
                st.caption(
                    f"Location: {lost['location']}"
                )
                st.caption(
                    f"Date: {lost['report_date']}"
                )

            with col2:
                st.markdown("**🟢 Found Item**")
                st.write(found["item_name"])
                st.caption(
                    f"Colour: {found['colour']}"
                )
                st.caption(
                    f"Location: {found['location']}"
                )
                st.caption(
                    f"Date: {found['report_date']}"
                )

            st.write("**Why it matched:**")

            if match["reasons"]:
                for reason in match["reasons"]:
                    st.write(f"✓ {reason}")
            else:
                st.write("Limited similarity detected.")

            st.warning(
                "This is only a potential match. "
                "Please verify the item before claiming it."
            )


# -------------------------------
# ALL SUBMITTED REPORTS
# -------------------------------
st.divider()
st.header("📋 All Reports")

if not reports:
    st.write("No reports have been submitted yet.")
else:
    for report in reports:
        with st.expander(
            f"{report['report_type']} — "
            f"{report['item_name']} "
            f"(Report #{report['id']})"
        ):
            st.write(f"Category: {report['category']}")
            st.write(f"Colour: {report['colour']}")
            st.write(f"Description: {report['description']}")
            st.write(f"Location: {report['location']}")
            st.write(f"Date: {report['report_date']}")

st.caption(
    "Campus Lost & Found Matcher | Student Hackathon Prototype"
)

