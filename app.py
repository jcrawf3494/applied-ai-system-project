"""PawPal+ Streamlit UI — front desk for a small pet-care business.

Streamlit re-runs this script top-to-bottom on every interaction, so all
persistent objects (the Scheduler, the intake queue, the last build result)
live in ``st.session_state``.

Pages (sidebar navigation)
--------------------------
Front desk ...... intake form. An owner (or a staff member doing intake on
                  their behalf) lists what a pet needs today, optionally names
                  a preferred staffer, and the matcher builds the day's
                  schedule — assigning each task to whoever is qualified,
                  on shift, and free, with a written reason per decision.
Day board ....... the run sheet for the working date: chronological view,
                  per-staffer view, unassigned work, conflict and allergy
                  warnings, mark-complete and manual time overrides.
Staff ........... the roster (shifts, skills, today's load), a full-week
                  schedule grid, and forms to add, edit, or remove employees.
                  Seeded with a default 10-person team whenever the saved
                  database has no staff, so the roster is never empty.
Pets & owners ... client records: owners, their pets, allergies and notes.

The sidebar also has "Load the demo day" — a fixture with 10 staffers and
20 pets whose requests deliberately collide, for testing the matcher.

UI notes: colors and widget internals come from .streamlit/config.toml;
the CSS block below handles chrome removal, typography, and the flat
"ops console" components (mastheads, stat strips, hairline rows).
"""
import html
from datetime import datetime, time, timedelta

import streamlit as st

from demo_data import build_demo_employees, load_demo
from pawpal_system import (
    Activity,
    DEFAULT_DURATIONS,
    Employee,
    Owner,
    Pet,
    Scheduler,
    TASK_TYPES,
    WEEKDAY_KEYS,
)
from storage import (
    DEFAULT_DB_PATH,
    app_state_from_json,
    app_state_to_json,
    clear_saved_data,
    load_app_state,
    save_app_state,
    snapshot_exists,
)

st.set_page_config(
    page_title="PawPal+ · ops desk",
    page_icon="🐾",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Look & feel. Base palette lives in .streamlit/config.toml; this block
# strips Streamlit's chrome and lays the ops-console system on top:
# Archivo (expanded) for display, Spline Sans for body, JetBrains Mono for
# anything that is data. Sections separate by hairlines and background
# shifts — no floating cards, no shadows, square corners throughout.
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900&family=JetBrains+Mono:wght@100..800&family=Spline+Sans:wght@300..700&display=swap');

    :root {
        --bg: #0a0b0d;
        --surface: #111318;
        --surface-2: #15181d;
        --line: #20252c;
        --line-2: #2c333c;
        --text: #e8e6e1;
        --muted: #8a919c;
        --faint: #5c6470;
        --accent: #ff4d00;
        --accent-hi: #ff7538;
        --ok: #46c288;
        --warn: #e3b341;
        --bad: #e5533c;
    }

    /* ---- strip the Streamlit chrome ---------------------------------- */
    #MainMenu, footer,
    header[data-testid="stHeader"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stStatusWidget"],
    [data-testid="InputInstructions"] { display: none !important; }

    .block-container {
        padding: 2.4rem 3.2rem 8rem;
        max-width: 1280px;
    }

    /* ---- base typography ---------------------------------------------- */
    html, body, .stApp {
        font-family: 'Spline Sans', 'Segoe UI', sans-serif;
    }
    /* Streamlit draws icons as Material Symbols ligatures — never re-font them,
       or the raw icon name ("keyboard_arrow_right") renders as text. */
    [data-testid="stIconMaterial"] {
        font-family: 'Material Symbols Rounded' !important;
    }
    .stApp { background: var(--bg); }
    h1, h2, h3, h4 {
        font-family: 'Archivo', sans-serif;
        font-stretch: 115%;
        color: var(--text);
    }
    hr { border-color: var(--line) !important; }

    /* widget labels read as console micro-labels */
    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.64rem !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.16em;
        color: var(--muted) !important;
    }
    [data-testid="stCaptionContainer"] p {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.66rem !important;
        letter-spacing: 0.05em;
        color: var(--faint) !important;
    }

    /* data entry in mono */
    .stTextInput input, .stNumberInput input,
    .stTimeInput input, .stDateInput input,
    .stSelectbox [data-baseweb="select"],
    .stMultiSelect [data-baseweb="select"] {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.82rem !important;
    }
    [data-testid="stSliderThumbValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        color: var(--accent-hi) !important;
    }

    /* ---- buttons: square, mono, quiet until touched ------------------- */
    .stButton > button, .stDownloadButton > button,
    .stFormSubmitButton > button {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.7rem !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        border-radius: 0 !important;
        border: 1px solid var(--line-2) !important;
        background: transparent !important;
        color: var(--text) !important;
        padding: 0.55rem 1.1rem !important;
        transition: border-color .15s, color .15s, background .15s;
    }
    .stButton > button:hover, .stDownloadButton > button:hover,
    .stFormSubmitButton > button:hover {
        border-color: var(--accent) !important;
        color: var(--accent-hi) !important;
        background: rgba(255, 77, 0, 0.06) !important;
    }
    .stButton > button[kind="primary"],
    [data-testid="stBaseButton-primary"] {
        background: var(--accent) !important;
        border-color: var(--accent) !important;
        color: #0a0b0d !important;
        width: 100%;
    }
    .stButton > button[kind="primary"]:hover,
    [data-testid="stBaseButton-primary"]:hover {
        background: var(--accent-hi) !important;
        border-color: var(--accent-hi) !important;
        color: #0a0b0d !important;
    }

    /* ---- forms / expanders / tabs / alerts ----------------------------- */
    div[data-testid="stForm"] {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 0;
        padding: 1.2rem 1.4rem;
    }
    [data-testid="stExpander"] details {
        background: transparent;
        border: 1px solid var(--line);
        border-radius: 0 !important;
    }
    [data-testid="stExpander"] summary p {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.68rem !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.14em;
        color: var(--muted) !important;
    }
    [data-testid="stExpander"] summary:hover p { color: var(--accent-hi) !important; }

    .stTabs [data-baseweb="tab-list"] {
        gap: 0;
        border-bottom: 1px solid var(--line);
    }
    .stTabs [data-baseweb="tab"] { background: transparent !important; }
    .stTabs [data-baseweb="tab"] p {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.68rem !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.14em;
    }
    .stTabs [data-baseweb="tab-highlight"] { background: var(--accent) !important; }

    [data-testid="stAlert"] {
        border-radius: 0 !important;
        border: 1px solid var(--line) !important;
        border-left-width: 2px !important;
        background: var(--surface) !important;
    }
    [data-testid="stAlert"] p { font-size: 0.8rem; }
    div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) { border-left-color: var(--ok) !important; }
    div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) { border-left-color: var(--warn) !important; }
    div[data-testid="stAlert"]:has([data-testid="stAlertContentError"])   { border-left-color: var(--bad) !important; }
    div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"])    { border-left-color: var(--line-2) !important; }

    /* ---- tables: ledger, not spreadsheet ------------------------------- */
    [data-testid="stTable"] table {
        border-collapse: collapse;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.76rem;
    }
    [data-testid="stTable"] thead th {
        font-size: 0.6rem !important;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.14em;
        color: var(--muted) !important;
        background: transparent !important;
        border: none !important;
        border-bottom: 1px solid var(--line-2) !important;
        text-align: left;
    }
    [data-testid="stTable"] tbody td {
        border: none !important;
        border-bottom: 1px solid var(--line) !important;
        color: var(--text);
    }
    [data-testid="stTable"] tbody tr:hover td { background: var(--surface); }
    [data-testid="stTable"] thead th:first-child,
    [data-testid="stTable"] tbody th { display: none; }  /* index column */

    /* ---- sidebar: dark rail -------------------------------------------- */
    [data-testid="stSidebar"] { border-right: 1px solid var(--line); }
    [data-testid="stSidebar"] .stButton > button,
    [data-testid="stSidebar"] .stDownloadButton > button { width: 100%; }
    [data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
        background: var(--surface);
        border: 1px dashed var(--line-2);
        border-radius: 0;
    }

    .sb-word {
        font-family: 'Archivo', sans-serif;
        font-stretch: 125%;
        font-weight: 800;
        font-size: 1.3rem;
        letter-spacing: 0.02em;
        text-transform: uppercase;
        color: var(--text);
        line-height: 1;
    }
    .sb-word i { color: var(--accent); font-style: normal; }
    .sb-sub {
        font: 500 0.58rem 'JetBrains Mono', monospace;
        letter-spacing: 0.26em;
        text-transform: uppercase;
        color: var(--faint);
        margin-top: 0.4rem;
    }
    .sb-sec {
        font: 600 0.58rem 'JetBrains Mono', monospace;
        letter-spacing: 0.24em;
        text-transform: uppercase;
        color: var(--faint);
        margin: 0.2rem 0 0.5rem;
    }

    /* nav radio → flat rail items */
    [data-testid="stSidebar"] [role="radiogroup"] { gap: 0; }
    [data-testid="stSidebar"] [role="radiogroup"] label {
        width: 100%;
        margin: 0;
        padding: 0.5rem 0.7rem;
        border-left: 2px solid transparent;
        border-radius: 0;
        cursor: pointer;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background: rgba(255, 255, 255, 0.03);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label > div:first-child { display: none; }
    [data-testid="stSidebar"] [role="radiogroup"] label p {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.72rem !important;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 0.16em;
        color: var(--muted);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        border-left-color: var(--accent);
        background: rgba(255, 77, 0, 0.07);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
        color: var(--text);
    }

    /* ---- bespoke components --------------------------------------------- */
    .mast {
        display: flex;
        align-items: flex-end;
        justify-content: space-between;
        border-bottom: 1px solid var(--line-2);
        padding-bottom: 1rem;
        margin-bottom: 1.6rem;
    }
    .mast .kicker {
        display: block;
        font: 600 0.6rem 'JetBrains Mono', monospace;
        letter-spacing: 0.28em;
        text-transform: uppercase;
        color: var(--accent);
        margin-bottom: 0.45rem;
    }
    .mast h1 {
        font-family: 'Archivo', sans-serif;
        font-stretch: 125%;
        font-weight: 800;
        font-size: 2rem;
        line-height: 1;
        letter-spacing: 0.01em;
        text-transform: uppercase;
        margin: 0;
        padding: 0;
    }
    .mast .meta {
        font: 500 0.7rem 'JetBrains Mono', monospace;
        letter-spacing: 0.08em;
        color: var(--muted);
        text-align: right;
        line-height: 1.8;
    }
    .mast .meta b { color: var(--accent-hi); font-weight: 600; }

    .sec {
        display: flex;
        align-items: center;
        gap: 0.9rem;
        margin: 1.7rem 0 0.9rem;
        font: 600 0.62rem 'JetBrains Mono', monospace;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--muted);
        white-space: nowrap;
    }
    .sec::after { content: ''; flex: 1; height: 1px; background: var(--line); }

    .statline {
        display: flex;
        flex-wrap: wrap;
        border-bottom: 1px solid var(--line);
        margin-bottom: 1.3rem;
    }
    .statline .stat {
        padding: 0.85rem 1.7rem 0.85rem 0;
        margin-right: 1.7rem;
        border-right: 1px solid var(--line);
    }
    .statline .stat:last-child { border-right: none; }
    .statline .v {
        font: 600 1.45rem 'JetBrains Mono', monospace;
        color: var(--text);
        line-height: 1.1;
    }
    .statline .k {
        font: 600 0.56rem 'JetBrains Mono', monospace;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--faint);
        margin-top: 0.3rem;
    }
    .statline .stat.acc .v { color: var(--accent-hi); }
    .statline .stat.ok .v { color: var(--ok); }
    .statline .stat.bad .v { color: var(--bad); }
    .statline .stat.warn .v { color: var(--warn); }

    .hint {
        background: var(--surface);
        border-left: 2px solid var(--accent);
        padding: 0.7rem 0.9rem;
        font: 400 0.72rem 'JetBrains Mono', monospace;
        color: var(--text);
        line-height: 1.8;
        margin: 0.2rem 0 0.9rem;
    }
    .hint b { color: var(--accent-hi); font-weight: 600; }

    .rowline {
        display: flex;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 0.8rem;
        padding: 0.7rem 0 0.15rem;
        border-top: 1px solid var(--line);
        font-size: 0.85rem;
    }
    .rowline .t {
        font: 600 0.76rem 'JetBrains Mono', monospace;
        color: var(--accent-hi);
        min-width: 6.8rem;
    }
    .rowline .pet { font-weight: 600; color: var(--text); }
    .rowline .d { color: var(--muted); }

    .qrow {
        display: flex;
        align-items: baseline;
        gap: 0.7rem;
        padding: 0.5rem 0 0.45rem;
        border-top: 1px solid var(--line);
        font-size: 0.78rem;
        line-height: 1.5;
    }
    .qrow .t { font: 600 0.7rem 'JetBrains Mono', monospace; color: var(--accent-hi); }
    .qrow .d { color: var(--muted); font-size: 0.72rem; }
    .qrow .pet { font-weight: 600; }

    .tag {
        font: 500 0.58rem 'JetBrains Mono', monospace;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        color: var(--muted);
        border: 1px solid var(--line-2);
        padding: 0.12rem 0.45rem;
        white-space: nowrap;
    }
    .tag.ok  { color: var(--ok);  border-color: rgba(70, 194, 136, 0.35); }
    .tag.bad { color: var(--bad); border-color: rgba(229, 83, 60, 0.4); }
    .tag.acc { color: var(--accent-hi); border-color: rgba(255, 77, 0, 0.4); }

    .staffline { padding: 0.65rem 0 0.15rem; border-top: 1px solid var(--line); }
    .staffline .who { font-weight: 600; }
    .staffline .shift { font: 500 0.68rem 'JetBrains Mono', monospace; color: var(--muted); }

    .mut {
        font: 400 0.7rem 'JetBrains Mono', monospace;
        color: var(--muted);
        letter-spacing: 0.03em;
        line-height: 1.7;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def esc(value) -> str:
    """HTML-escape user-entered text before it lands in a markup block."""
    return html.escape(str(value))


def mast(kicker: str, title: str, meta_html: str = ""):
    """Page masthead: numbered kicker, display title, right-aligned meta."""
    st.markdown(
        f"<div class='mast'><div><span class='kicker'>{esc(kicker)}</span>"
        f"<h1>{esc(title)}</h1></div><div class='meta'>{meta_html}</div></div>",
        unsafe_allow_html=True,
    )


def sec(label: str):
    """Section marker: mono micro-label with a trailing hairline."""
    st.markdown(f"<div class='sec'>{esc(label)}</div>", unsafe_allow_html=True)


def statline(stats):
    """Flat stat strip — (label, value, tone) triples separated by hairlines."""
    cells = "".join(
        f"<div class='stat {tone}'><div class='v'>{esc(value)}</div>"
        f"<div class='k'>{esc(label)}</div></div>"
        for label, value, tone in stats
    )
    st.markdown(f"<div class='statline'>{cells}</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
# Bumping the version forces a clean rebuild when the backend classes change
# shape between hot-reloads (stale objects in session_state lack new fields).
APP_STATE_VERSION = 7

if st.session_state.get("state_version") != APP_STATE_VERSION:
    # Load everything previously saved to disk — pets, owners, staff, booked
    # tasks, the intake queue, and the last matcher build — so the whole
    # working picture survives a restart. Clean state on first run.
    loaded_scheduler, loaded_queue, loaded_build = load_app_state()
    st.session_state.scheduler = loaded_scheduler
    st.session_state.request_queue = loaded_queue  # intake awaiting the matcher
    st.session_state.last_build = loaded_build     # last matcher result
    st.session_state.state_version = APP_STATE_VERSION
    if not loaded_scheduler.employees:
        # The business always has its core team: if the snapshot has no staff
        # (first run, or cleared data), seed the default 10-person roster and
        # save it — the Staff page is never empty, pets or no pets.
        for employee in build_demo_employees():
            loaded_scheduler.add_employee(employee)
        save_app_state(loaded_scheduler, loaded_queue, loaded_build)

scheduler: Scheduler = st.session_state.scheduler


def persist():
    """Write the full app state to disk. Call after any change to the data —
    including queue edits, so the intake list survives a relaunch too."""
    save_app_state(
        scheduler,
        st.session_state.request_queue,
        st.session_state.last_build,
    )

WEEKDAY_LABELS = {
    "mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
    "fri": "Friday", "sat": "Saturday", "sun": "Sunday",
}

# Business hours drive the default working date: after close, the desk is
# effectively prepping the next open day. Closed Sundays; doors close at 7pm.
OPEN_DAYS = {"mon", "tue", "wed", "thu", "fri", "sat"}
CLOSE_TIME = time(19, 0)


def default_work_date():
    """Today while the business is open; otherwise the next open day.

    Before 7pm on an open day → today. At/after 7pm → tomorrow. Closed days
    (and after-hours rollovers that land on one) advance to the next open day.
    """
    now = datetime.now()
    candidate = now.date()
    if now.time() >= CLOSE_TIME:
        candidate += timedelta(days=1)
    while WEEKDAY_KEYS[candidate.weekday()] not in OPEN_DAYS:
        candidate += timedelta(days=1)
    return candidate


def all_pets():
    """Every pet across every owner, with a handle back to its owner."""
    return [(owner, pet) for owner in scheduler.owners for pet in owner.pets]


def run_matcher(date_str: str):
    """Run the staffing engine for a date and cache the result for display."""
    entries = scheduler.build_staffed_schedule(date_str)
    st.session_state.last_build = {"date": date_str, "entries": entries}
    persist()  # the matcher assigns times/staff — save the updated schedule
    return entries


# ---------------------------------------------------------------------------
# Sidebar — brand, navigation, working date, demo loader
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        "<div class='sb-word'>PawPal<i>+</i></div>"
        "<div class='sb-sub'>Ops desk · Maple Hollow</div>",
        unsafe_allow_html=True,
    )
    st.divider()

    page = st.radio(
        "Where to?",
        ["Front desk", "Day board", "Staff", "Pets & owners"],
        label_visibility="collapsed",
    )

    st.divider()
    work_date = st.date_input("Working date", value=default_work_date(), key="work_date")
    work_date_str = str(work_date)
    weekday_name = WEEKDAY_LABELS[WEEKDAY_KEYS[work_date.weekday()]]
    st.caption(weekday_name.upper())

    st.divider()
    st.markdown("<div class='sb-sec'>Demo fixture</div>", unsafe_allow_html=True)
    if st.button("Load the demo day"):
        summary = load_demo(scheduler, work_date_str)
        st.session_state.request_queue = []
        st.session_state.last_build = None
        persist()  # demo data replaces everything — save the new state
        st.success(
            f"Loaded {summary['employees']} staffers, {summary['pets']} pets, "
            f"and {summary['tasks']} requests onto {work_date_str}."
        )
    st.caption("10 staffers · 20 pets · colliding requests. Then run the matcher.")

    st.divider()
    st.markdown("<div class='sb-sec'>Data</div>", unsafe_allow_html=True)
    st.caption(
        "Auto-saves to this computer."
        if snapshot_exists()
        else "Nothing saved yet."
    )

    with st.expander("Backup & restore"):
        # Save-now is a no-op safety net; the app already saves after each change.
        if st.button("Save now"):
            persist()
            st.success("Saved.")

        # Export: hand the user a downloadable copy of the whole database,
        # including the intake queue and the last matcher build.
        st.download_button(
            "Export backup (.json)",
            data=app_state_to_json(
                scheduler,
                st.session_state.request_queue,
                st.session_state.last_build,
            ),
            file_name="pawpal_backup.json",
            mime="application/json",
        )

        # Import: replace everything with an uploaded backup file.
        uploaded = st.file_uploader("Import a backup", type="json", key="import_file")
        if uploaded is not None and st.button("Load this backup"):
            try:
                loaded_scheduler, loaded_queue, loaded_build = app_state_from_json(
                    uploaded.getvalue().decode("utf-8")
                )
                st.session_state.scheduler = loaded_scheduler
                st.session_state.request_queue = loaded_queue
                st.session_state.last_build = loaded_build
                save_app_state(loaded_scheduler, loaded_queue, loaded_build)
                st.success("Backup loaded.")
                st.rerun()
            except (ValueError, KeyError, TypeError):
                st.error("That file doesn't look like a PawPal+ backup.")

        # Clear: wipe the in-memory state and the file on disk, then re-seed
        # the default roster so the business never loses its core team.
        if st.button("Clear all data"):
            st.session_state.scheduler = Scheduler()
            st.session_state.request_queue = []
            st.session_state.last_build = None
            clear_saved_data()
            for employee in build_demo_employees():
                st.session_state.scheduler.add_employee(employee)
            save_app_state(st.session_state.scheduler, [], None)
            st.success("Client data cleared — default roster restored.")
            st.rerun()


def page_meta() -> str:
    """Masthead meta: working date + weekday, in mono."""
    return f"<b>{esc(work_date_str)}</b><br>{esc(weekday_name.upper())}"


# ---------------------------------------------------------------------------
# Page: Front desk (intake + matcher)
# ---------------------------------------------------------------------------
def page_front_desk():
    mast("01 · Intake", "Front desk", page_meta())

    # Off-center composition: intake desk on the left, live rail on the right.
    col_main, col_rail = st.columns([7, 3], gap="large")

    with col_main:
        # -- Who's doing the intake ---------------------------------------
        mode = st.radio(
            "Intake by",
            ["Pet owner", "Staff member (on behalf of an owner)"],
            horizontal=True,
        )
        staff_names = [e.name for e in scheduler.employees]
        intake_by = None
        if mode.startswith("Staff"):
            if staff_names:
                intake_by = st.selectbox("Staff member doing the intake", staff_names)
                st.caption(f"LOGGED AS {intake_by.upper()} — LIVE AVAILABILITY ON")
            else:
                st.warning("No employees on the roster yet — add some on the Staff page.")

        # -- Which pet -------------------------------------------------------
        pets = all_pets()
        if not pets:
            st.info("No pets on file. Add one below, or load the demo day.")
        pet_labels = [f"{p.name} — {o.name}" for o, p in pets]
        chosen_pet = None
        if pet_labels:
            chosen_label = st.selectbox("Pet", pet_labels)
            chosen_pet = pets[pet_labels.index(chosen_label)][1]
            file_notes = []
            if chosen_pet.allergies:
                file_notes.append(
                    f"<b>allergies:</b> {esc(', '.join(chosen_pet.allergies))}"
                )
            if chosen_pet.notes:
                file_notes.append(esc(chosen_pet.notes))
            if file_notes:
                st.markdown(
                    f"<div class='mut'>{' · '.join(file_notes)}</div>",
                    unsafe_allow_html=True,
                )

        with st.expander("New client — add owner & pet"):
            with st.form("quick_add_form", clear_on_submit=True):
                col1, col2 = st.columns(2)
                with col1:
                    new_owner_name = st.text_input("Owner")
                    new_pet_name = st.text_input("Pet")
                    new_breed = st.text_input("Breed")
                with col2:
                    new_contact = st.text_input("Contact")
                    new_allergies = st.text_input("Allergies (comma-separated)")
                    new_notes = st.text_input("Notes")
                if st.form_submit_button("Add client"):
                    if not new_owner_name.strip() or not new_pet_name.strip():
                        st.warning("Owner name and pet name are both needed.")
                    else:
                        owner = next(
                            (o for o in scheduler.owners if o.name == new_owner_name.strip()),
                            None,
                        )
                        if owner is None:
                            owner = Owner(
                                name=new_owner_name.strip(),
                                contact_info=new_contact.strip(),
                                payment_info="",
                            )
                            scheduler.add_owner(owner)
                        pet = Pet(
                            name=new_pet_name.strip(),
                            breed=new_breed.strip(),
                            allergies=[a.strip() for a in new_allergies.split(",") if a.strip()],
                            notes=new_notes.strip(),
                        )
                        owner.link_owner_to_pet(pet)
                        persist()
                        st.success(f"Welcome, {pet.name}. Pick them in the dropdown above.")
                        st.rerun()

    if chosen_pet is None:
        return

    with col_main:
        # -- Build the request ------------------------------------------------
        sec(f"Request · {chosen_pet.name} · {work_date_str}")

        col_a, col_b, col_c = st.columns([2, 3, 2])
        with col_a:
            task_type = st.selectbox("Task", TASK_TYPES, key="fd_type")
        with col_b:
            task_desc = st.text_input(
                "Description",
                placeholder="e.g. Solo walk, quiet route",
                key="fd_desc",
            )
        with col_c:
            requested_time = st.time_input("Time", value=time(9, 0), key="fd_time")

        col_d, col_e, col_f = st.columns([2, 2, 3])
        with col_d:
            priority = st.slider("Priority · 1 = must", 1, 5, 3, key="fd_priority")
        with col_e:
            duration = st.number_input(
                "Duration (min)",
                min_value=5, max_value=240, step=5,
                value=DEFAULT_DURATIONS.get(task_type, 30),
                key=f"fd_dur_{task_type}",
            )
        with col_f:
            preferred = st.selectbox(
                "Preferred staffer",
                ["No preference"] + staff_names,
                key="fd_pref",
                help="If they're qualified and have an opening, they get the task.",
            )

        requested_str = requested_time.strftime("%H:%M")

        if st.button("Add to today's request"):
            st.session_state.request_queue.append({
                "pet": chosen_pet.name,
                "type": task_type,
                "desc": task_desc.strip() or f"{task_type.capitalize()} for {chosen_pet.name}",
                "time": requested_str,
                "priority": int(priority),
                "duration": int(duration),
                "preferred": "" if preferred == "No preference" else preferred,
                "taken_by": intake_by or "owner",
            })
            persist()  # queued intake survives a relaunch too
            st.rerun()

    # -- Right rail: live hints, the queue, and the trigger --------------------
    queue = st.session_state.request_queue
    already_booked = [
        t for t in scheduler.get_tasks_by_date(work_date_str) if not t.is_complete
    ]

    with col_rail:
        # Live hints — for staff doing intake, show who could actually take this.
        if intake_by is not None and scheduler.employees:
            options = scheduler.suggest_options(
                work_date_str, task_type, int(duration), after=requested_str
            )
            if options:
                listing = "<br>".join(
                    f"{esc(e.name)} — <b>{esc(slot)}</b>" for e, slot in options
                )
                st.markdown(
                    f"<div class='hint'><b>{esc(task_type)}</b> openings after "
                    f"{esc(requested_str)}<br>{listing}</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.warning(
                    f"Nobody who handles {task_type} has an opening after "
                    f"{requested_str} on {work_date_str}. Try an earlier time "
                    "or another day."
                )
            if preferred != "No preference":
                pref_emp = scheduler.get_employee(preferred)
                if pref_emp is not None and not pref_emp.can_do(task_type):
                    st.warning(
                        f"{preferred} doesn't handle {task_type} tasks — the "
                        "matcher will pick someone else and say so."
                    )

        sec(f"Queue · {len(queue)}")
        if not queue:
            st.markdown(
                "<div class='mut'>Empty. Requests collect here before the "
                "matcher runs.</div>",
                unsafe_allow_html=True,
            )
        for idx, item in enumerate(queue):
            row, remove = st.columns([8, 1])
            with row:
                pref_note = f" · wants {esc(item['preferred'])}" if item["preferred"] else ""
                st.markdown(
                    f"<div class='qrow'><span class='t'>{esc(item['time'])}</span>"
                    f"<span><span class='pet'>{esc(item['pet'])}</span> — "
                    f"{esc(item['desc'])}<br><span class='d'>{esc(item['type'])} · "
                    f"{esc(item['duration'])} min · P{esc(item['priority'])}"
                    f"{pref_note}</span></span></div>",
                    unsafe_allow_html=True,
                )
            with remove:
                if st.button("✕", key=f"fd_remove_{idx}"):
                    queue.pop(idx)
                    persist()
                    st.rerun()

        if already_booked:
            st.caption(
                f"{len(already_booked)} TASK(S) ALREADY BOOKED — "
                "THE MATCHER RE-PLANS THE WHOLE DAY"
            )

        if st.button("Run the matcher", type="primary"):
            if not queue and not already_booked:
                st.warning("Nothing to schedule yet — add a task first.")
            else:
                for item in queue:
                    pet = next(
                        (p for _, p in all_pets() if p.name == item["pet"]), None
                    )
                    if pet is None:
                        continue
                    pet.add_activity(
                        Activity(
                            type=item["type"],
                            description=item["desc"],
                            date=work_date_str,
                            time=item["time"],
                            duration_minutes=item["duration"],
                            priority=item["priority"],
                            preferred_employee=item["preferred"],
                        )
                    )
                st.session_state.request_queue = []
                run_matcher(work_date_str)
                st.rerun()

    # -- Show the last build (full width, below the split) ---------------------
    build = st.session_state.last_build
    if build and build["date"] == work_date_str:
        entries = build["entries"]
        placed = [e for e in entries if e.employee_name]
        stranded = [e for e in entries if not e.employee_name]
        missed_prefs = [e for e in placed if e.preference_honored is False]
        allergy_warnings = scheduler.check_allergy_conflicts(work_date_str)

        sec(f"Build · {work_date_str}")
        statline([
            ("Placed", len(placed), "ok" if placed else ""),
            ("Unstaffed", len(stranded), "bad" if stranded else ""),
            ("Pref misses", len(missed_prefs), "warn" if missed_prefs else ""),
            ("Allergy flags", len(allergy_warnings), "warn" if allergy_warnings else ""),
        ])

        if placed:
            st.table([
                {
                    "Time": f"{e.scheduled_time}–{e.activity.end_time()}",
                    "Pet": e.activity.pet_name,
                    "Task": e.activity.description,
                    "Staffer": e.employee_name,
                    "Priority": e.activity.priority,
                }
                for e in placed
            ])
        if stranded:
            st.error(
                f"{len(stranded)} task(s) couldn't be staffed — they need a "
                "human decision:"
            )
            for e in stranded:
                st.markdown(
                    f"- **{e.activity.pet_name} — {e.activity.description}**: {e.reason}"
                )

        if missed_prefs:
            st.warning("Owner preferences we couldn't honor:")
            for e in missed_prefs:
                st.markdown(f"- {e.activity.pet_name} — {e.activity.description}: {e.reason}")

        for warning in allergy_warnings:
            st.warning(warning)

        with st.expander("Decision log — why each task landed where it did"):
            for e in entries:
                who = e.employee_name or "unassigned"
                when = e.scheduled_time or "—"
                st.markdown(
                    f"- **{when}** · {e.activity.pet_name} · "
                    f"{e.activity.description} → **{who}**. {e.reason}"
                )


# ---------------------------------------------------------------------------
# Page: Day board
# ---------------------------------------------------------------------------
def page_day_board():
    mast("02 · Operations", "Day board", page_meta())

    day_tasks = scheduler.get_daily_schedule(work_date_str)
    if not day_tasks:
        st.info("Nothing booked for this date. Take a request at the Front desk.")
        return

    conflicts = scheduler.detect_conflicts(work_date_str)
    allergy_warnings = scheduler.check_allergy_conflicts(work_date_str)
    stranded = scheduler.unassigned_tasks(work_date_str)
    done = [t for t in day_tasks if t.is_complete]

    statline([
        ("Tasks", len(day_tasks), ""),
        ("Done", len(done), "ok" if done else ""),
        ("Unstaffed", len(stranded), "bad" if stranded else ""),
        ("Conflicts", len(conflicts), "bad" if conflicts else ""),
        ("Allergy flags", len(allergy_warnings), "warn" if allergy_warnings else ""),
    ])

    if st.button("Re-run the matcher for this day"):
        run_matcher(work_date_str)
        st.rerun()

    for warning in conflicts:
        st.warning(warning)
    for warning in allergy_warnings:
        st.warning(warning)
    if stranded:
        st.error(
            f"{len(stranded)} task(s) have no staffer — re-run the matcher "
            "or adjust times/staff."
        )

    tab_sheet, tab_staff = st.tabs(["Run sheet", "By staffer"])

    with tab_sheet:
        for i, t in enumerate(day_tasks):
            status_tag = (
                "<span class='tag ok'>done</span>" if t.is_complete
                else "<span class='tag'>open</span>"
            )
            who_tag = (
                f"<span class='tag acc'>{esc(t.caretaker_name)}</span>"
                if t.caretaker_name
                else "<span class='tag bad'>unassigned</span>"
            )
            st.markdown(
                f"<div class='rowline'><span class='t'>{esc(t.time)}–{esc(t.end_time())}</span>"
                f"<span class='pet'>{esc(t.pet_name)}</span>"
                f"<span class='d'>{esc(t.description)}</span>"
                f"{who_tag}<span class='tag'>P{esc(t.priority)}</span>{status_tag}</div>",
                unsafe_allow_html=True,
            )
            col_a, col_b, col_c = st.columns([1, 1, 4])
            with col_a:
                if not t.is_complete and st.button("Done", key=f"db_done_{i}"):
                    next_task = scheduler.mark_task_complete(t)
                    persist()
                    if next_task is not None:
                        st.success(f"Next {t.frequency} occurrence created for {next_task.date}.")
                    st.rerun()
            with col_b:
                new_time = st.time_input(
                    "Move to",
                    value=datetime.strptime(t.time, "%H:%M").time(),
                    key=f"db_time_{i}",
                    label_visibility="collapsed",
                )
            with col_c:
                if st.button("Move", key=f"db_move_{i}"):
                    scheduler.change_task_time(t, new_time.strftime("%H:%M"))
                    persist()
                    st.success(
                        f"Moved to {new_time.strftime('%H:%M')}. Manual moves "
                        "aren't re-checked — re-run the matcher to be safe."
                    )
                    st.rerun()

    with tab_staff:
        if not scheduler.employees:
            st.info("No staff on the roster yet.")
        for employee in scheduler.employees:
            todays = sorted(
                (a for a in employee.assignments if a.date == work_date_str),
                key=lambda a: a.time,
            )
            shift = employee.shift_label(work_date_str)
            if shift == "off" and not todays:
                continue
            st.markdown(
                f"<div class='staffline'><span class='who'>{esc(employee.name)}</span> "
                f"<span class='shift'>· {esc(employee.role)} · shift {esc(shift)}</span></div>",
                unsafe_allow_html=True,
            )
            if todays:
                for a in todays:
                    mark = "✓" if a.is_complete else "·"
                    st.markdown(
                        f"<div class='mut' style='padding-left:1rem'>{mark} "
                        f"{esc(a.time)}–{esc(a.end_time())} — {esc(a.pet_name)}: "
                        f"{esc(a.description)}</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.markdown(
                    "<div class='mut' style='padding-left:1rem'>On shift, "
                    "nothing assigned yet.</div>",
                    unsafe_allow_html=True,
                )


# ---------------------------------------------------------------------------
# Page: Staff
# ---------------------------------------------------------------------------
def page_staff():
    mast("03 · Roster", "Staff", page_meta())

    employees = scheduler.employees
    on_shift = [e for e in employees if e.shift_label(work_date_str) != "off"]
    booked_today = sum(
        len([a for a in e.assignments if a.date == work_date_str])
        for e in employees
    )
    statline([
        ("On staff", len(employees), ""),
        (f"On shift · {weekday_name[:3]}", len(on_shift), "ok" if on_shift else "warn"),
        ("Tasks booked", booked_today, "acc" if booked_today else ""),
    ])

    tab_today, tab_week = st.tabs(["Today", "Full week"])

    with tab_today:
        if employees:
            st.table([
                {
                    "Name": e.name,
                    "Title": e.role,
                    "Handles": ", ".join(e.skills),
                    f"Shift ({weekday_name[:3]})": e.shift_label(work_date_str),
                    "Booked today": (
                        f"{len([a for a in e.assignments if a.date == work_date_str])} tasks · "
                        f"{e.minutes_assigned(work_date_str)} min"
                    ),
                }
                for e in employees
            ])
        else:
            st.info("Roster's empty. Add someone below — the default team returns on restart or after 'Clear all data'.")

    with tab_week:
        if employees:
            st.table([
                {
                    "Name": e.name,
                    "Title": e.role,
                    **{
                        key.capitalize(): (
                            ", ".join(f"{s}–{en}" for s, en in e.shifts.get(key, []))
                            or "—"
                        )
                        for key in WEEKDAY_KEYS
                    },
                }
                for e in employees
            ])
        else:
            st.info("Roster's empty. Add someone below — the default team returns on restart or after 'Clear all data'.")

    col_add, col_edit = st.columns([1, 1], gap="large")

    # -- Add ------------------------------------------------------------------
    with col_add:
        sec("Add to roster")
        with st.form("staff_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                emp_name = st.text_input("Name")
                emp_role = st.text_input("Title / role", placeholder="e.g. Dog walker")
                emp_contact = st.text_input("Contact")
            with col2:
                emp_skills = st.multiselect("Handles", TASK_TYPES)
                emp_days = st.multiselect(
                    "Days on",
                    list(WEEKDAY_LABELS.values()),
                    default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                )
                shift_col1, shift_col2 = st.columns(2)
                with shift_col1:
                    emp_start = st.time_input("Shift starts", value=time(9, 0))
                with shift_col2:
                    emp_end = st.time_input("Shift ends", value=time(17, 0))
            if st.form_submit_button("Add to roster"):
                if not emp_name.strip():
                    st.warning("A name would help.")
                elif scheduler.get_employee(emp_name.strip()) is not None:
                    st.warning("That name is already on the roster.")
                elif not emp_skills:
                    st.warning("Pick at least one thing they handle.")
                elif emp_start >= emp_end:
                    st.warning("The shift has to end after it starts.")
                else:
                    day_keys = [
                        key for key, label in WEEKDAY_LABELS.items() if label in emp_days
                    ]
                    scheduler.add_employee(
                        Employee(
                            name=emp_name.strip(),
                            role=emp_role.strip() or "Pet care specialist",
                            contact_info=emp_contact.strip(),
                            skills=emp_skills,
                            shifts={
                                key: [(emp_start.strftime("%H:%M"), emp_end.strftime("%H:%M"))]
                                for key in day_keys
                            },
                        )
                    )
                    persist()
                    st.success(f"{emp_name.strip()} is on the roster.")
                    st.rerun()

    # -- Edit / remove ----------------------------------------------------------
    with col_edit:
        sec("Edit staffer")
        if not employees:
            st.markdown("<div class='mut'>Nobody to edit yet.</div>", unsafe_allow_html=True)
            return
        target_name = st.selectbox("Staffer", [e.name for e in employees], key="edit_pick")
        emp = scheduler.get_employee(target_name)
        if emp is None:
            return
        # The form key includes the staffer, so switching the picker rebuilds
        # the fields with that person's current values pre-filled.
        with st.form(f"edit_form_{target_name}"):
            col1, col2 = st.columns(2)
            with col1:
                ed_name = st.text_input("Name", value=emp.name)
                ed_role = st.text_input("Title / role", value=emp.role)
                ed_contact = st.text_input("Contact", value=emp.contact_info)
            with col2:
                ed_skills = st.multiselect(
                    "Handles", TASK_TYPES,
                    default=[s for s in emp.skills if s in TASK_TYPES],
                )
                active_days = [
                    WEEKDAY_LABELS[key] for key in WEEKDAY_KEYS if emp.shifts.get(key)
                ]
                ed_days = st.multiselect(
                    "Days on", list(WEEKDAY_LABELS.values()), default=active_days,
                )
                first_windows = next(
                    (emp.shifts[key] for key in WEEKDAY_KEYS if emp.shifts.get(key)),
                    [],
                )
                if first_windows:
                    start_default = datetime.strptime(first_windows[0][0], "%H:%M").time()
                    end_default = datetime.strptime(first_windows[0][1], "%H:%M").time()
                else:
                    start_default, end_default = time(9, 0), time(17, 0)
                shift_col1, shift_col2 = st.columns(2)
                with shift_col1:
                    ed_start = st.time_input("Shift starts", value=start_default)
                with shift_col2:
                    ed_end = st.time_input("Shift ends", value=end_default)
            st.caption("ONE WINDOW PER DAY — SAVING REPLACES SPLIT SHIFTS")
            save_col, remove_col = st.columns(2)
            with save_col:
                do_save = st.form_submit_button("Save changes")
            with remove_col:
                do_remove = st.form_submit_button("Remove staffer")

        if do_save:
            new_name = ed_name.strip()
            if not new_name:
                st.warning("A name would help.")
            elif new_name != emp.name and scheduler.get_employee(new_name) is not None:
                st.warning("That name is already on the roster.")
            elif not ed_skills:
                st.warning("Pick at least one thing they handle.")
            elif ed_start >= ed_end:
                st.warning("The shift has to end after it starts.")
            else:
                if new_name != emp.name:
                    # Tasks reference staffers by name — keep them in sync.
                    old_name = emp.name
                    for activity in scheduler.get_all_tasks():
                        if activity.caretaker_name == old_name:
                            activity.caretaker_name = new_name
                        if activity.preferred_employee == old_name:
                            activity.preferred_employee = new_name
                emp.name = new_name
                emp.role = ed_role.strip() or "Pet care specialist"
                emp.contact_info = ed_contact.strip()
                emp.skills = list(ed_skills)
                day_keys = [
                    key for key, label in WEEKDAY_LABELS.items() if label in ed_days
                ]
                emp.shifts = {
                    key: [(ed_start.strftime("%H:%M"), ed_end.strftime("%H:%M"))]
                    for key in day_keys
                }
                persist()
                st.success(f"{new_name} updated.")
                st.rerun()

        if do_remove:
            # Free up their pending tasks so the matcher can re-place them.
            for activity in scheduler.get_all_tasks():
                if activity.caretaker_name == emp.name and not activity.is_complete:
                    activity.caretaker_name = ""
            scheduler.employees.remove(emp)
            persist()
            st.success(f"{target_name} removed from the roster.")
            st.rerun()


# ---------------------------------------------------------------------------
# Page: Pets & owners
# ---------------------------------------------------------------------------
def page_pets():
    mast("04 · Clients", "Pets & owners", page_meta())

    # Records on the left, new-client intake in a narrow rail on the right.
    col_records, col_form = st.columns([7, 3], gap="large")

    with col_records:
        if not scheduler.owners:
            st.info("No clients yet. Add them on the right, or load the demo day.")
        for owner in scheduler.owners:
            with st.expander(f"{owner.name} — {len(owner.pets)} pet(s)"):
                st.caption(f"CONTACT: {owner.contact_info or '—'}")
                for pet in owner.pets:
                    todays = [
                        a for a in pet.activities
                        if a.date == work_date_str and not a.is_complete
                    ]
                    allergy_note = (
                        f" · allergies: {', '.join(pet.allergies)}" if pet.allergies else ""
                    )
                    st.markdown(f"**{pet.name}** ({pet.breed}){allergy_note}")
                    if pet.notes:
                        st.markdown(
                            f"<div class='mut'>{esc(pet.notes)}</div>",
                            unsafe_allow_html=True,
                        )
                    st.markdown(
                        f"<div class='mut'>{len(todays)} task(s) on "
                        f"{esc(work_date_str)}</div>",
                        unsafe_allow_html=True,
                    )

    with col_form:
        sec("New client")
        with st.form("pets_form", clear_on_submit=True):
            owner_pick = st.selectbox(
                "Owner",
                ["— new owner —"] + [o.name for o in scheduler.owners],
            )
            po_name = st.text_input("New owner's name (if new)")
            po_contact = st.text_input("Contact")
            pp_name = st.text_input("Pet")
            pp_breed = st.text_input("Breed")
            pp_allergies = st.text_input("Allergies (comma-separated)")
            pp_notes = st.text_input("Notes")
            if st.form_submit_button("Save"):
                if owner_pick == "— new owner —" and not po_name.strip():
                    st.warning("Give the new owner a name.")
                elif not pp_name.strip():
                    st.warning("Give the pet a name.")
                else:
                    if owner_pick == "— new owner —":
                        owner = Owner(
                            name=po_name.strip(),
                            contact_info=po_contact.strip(),
                            payment_info="",
                        )
                        scheduler.add_owner(owner)
                    else:
                        owner = next(o for o in scheduler.owners if o.name == owner_pick)
                    owner.link_owner_to_pet(
                        Pet(
                            name=pp_name.strip(),
                            breed=pp_breed.strip(),
                            allergies=[
                                a.strip() for a in pp_allergies.split(",") if a.strip()
                            ],
                            notes=pp_notes.strip(),
                        )
                    )
                    persist()
                    st.success(f"{pp_name.strip()} added under {owner.name}.")
                    st.rerun()


# ---------------------------------------------------------------------------
# Route to the chosen page
# ---------------------------------------------------------------------------
if page == "Front desk":
    page_front_desk()
elif page == "Day board":
    page_day_board()
elif page == "Staff":
    page_staff()
else:
    page_pets()
