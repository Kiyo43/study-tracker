
import sqlite3
from datetime import datetime, date, timedelta
import pandas as pd
import streamlit as st

DB_PATH = "tracker.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def get_config(cur, key: str):
    cur.execute("SELECT value FROM config WHERE key=?", (key,))
    row = cur.fetchone()
    return row["value"] if row else None

def set_config(cur, key: str, value: str):
    cur.execute(
        "INSERT INTO config(key,value) VALUES (?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS module (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            aktiv INTEGER NOT NULL DEFAULT 1
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS testtyp (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            gewicht REAL NOT NULL DEFAULT 1.0,
            xp_mult REAL NOT NULL DEFAULT 1.0
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS rang (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            xp_min INTEGER NOT NULL UNIQUE
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS test (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            datum TEXT NOT NULL,
            modul_id INTEGER NOT NULL,
            testtyp_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            punkte_erreicht REAL,
            punkte_max REAL,
            minuten INTEGER,
            fehler TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(modul_id) REFERENCES module(id),
            FOREIGN KEY(testtyp_id) REFERENCES testtyp(id)
        )"""
    )

    # Seed defaults
    cur.execute("SELECT COUNT(*) AS c FROM module")
    if cur.fetchone()["c"] == 0:
        cur.executemany(
            "INSERT INTO module(name, aktiv) VALUES (?,1)",
            [("Wirtschaftsrecht",), ("Statistik",), ("Psychologie",)],
        )

    cur.execute("SELECT COUNT(*) AS c FROM testtyp")
    if cur.fetchone()["c"] == 0:
        cur.executemany(
            "INSERT INTO testtyp(name, gewicht, xp_mult) VALUES (?,?,?)",
            [
                ("Mini-Test", 1.0, 1.0),
                ("Teilklausur", 1.5, 1.5),
                ("Simulation", 2.0, 2.0),
            ],
        )

    cur.execute("SELECT COUNT(*) AS c FROM rang")
    if cur.fetchone()["c"] == 0:
        cur.executemany(
            "INSERT INTO rang(name, xp_min) VALUES (?,?)",
            [
                ("Rookie", 0),
                ("Grinder", 250),
                ("Operator", 700),
                ("Strategist", 1400),
                ("Mastermind", 2500),
            ],
        )

    if not get_config(cur, "semester_start"):
        set_config(cur, "semester_start", date.today().replace(day=1).isoformat())

    conn.commit()
    conn.close()

def fetch_tests(conn) -> pd.DataFrame:
    q = """
    SELECT
      t.id, t.datum, t.status, t.punkte_erreicht, t.punkte_max, t.minuten, t.fehler, t.created_at,
      m.name AS modul,
      tt.name AS testtyp, tt.gewicht AS gewicht, tt.xp_mult AS xp_mult
    FROM test t
    JOIN module m ON m.id = t.modul_id
    JOIN testtyp tt ON tt.id = t.testtyp_id
    ORDER BY t.datum DESC, t.id DESC
    """
    df = pd.read_sql_query(q, conn)
    if not df.empty:
        df["datum"] = pd.to_datetime(df["datum"]).dt.date
        df["quote"] = df.apply(
            lambda r: (r["punkte_erreicht"] / r["punkte_max"])
            if (r["status"] == "ERLEDIGT" and r["punkte_max"] and r["punkte_max"] > 0)
            else None,
            axis=1,
        )
        df["xp"] = df.apply(
            lambda r: int(round((r["quote"] or 0) * 100 * float(r["xp_mult"])))
            if r["status"] == "ERLEDIGT"
            else 0,
            axis=1,
        )
    return df

def calc_window(df: pd.DataFrame, start: date | None) -> dict:
    d = df.copy()
    d = d[d["status"] == "ERLEDIGT"]
    if start:
        d = d[d["datum"] >= start]
    if d.empty:
        return {"tests": 0, "minuten": 0, "avg_prozent": 0.0, "xp": 0}

    d2 = d.dropna(subset=["quote"]).copy()
    if d2.empty:
        avg = 0.0
    else:
        w = d2["gewicht"].astype(float)
        avg = float((d2["quote"] * w).sum() / w.sum()) if w.sum() else 0.0

    minutes = int(d["minuten"].fillna(0).sum())
    xp = int(d["xp"].sum())
    return {"tests": int(len(d)), "minuten": minutes, "avg_prozent": round(avg * 100, 1), "xp": xp}

def calc_streak(df: pd.DataFrame) -> int:
    d = df[df["status"] == "ERLEDIGT"].copy()
    if d.empty:
        return 0
    days = set(d["datum"].tolist())
    streak = 0
    cur = date.today()
    while cur in days:
        streak += 1
        cur = cur - timedelta(days=1)
    return streak

def rank_for_xp(conn, xp: int) -> str:
    r = pd.read_sql_query("SELECT name, xp_min FROM rang ORDER BY xp_min ASC", conn)
    if r.empty:
        return "Rookie"
    eligible = r[r["xp_min"] <= xp]
    if eligible.empty:
        return r.iloc[0]["name"]
    return eligible.iloc[-1]["name"]

def inject_css():
    st.markdown(
        """
    <style>
      .stApp { background: #0b0f14; color: #e6edf3; }
      h1,h2,h3 { color: #e6edf3; }
      div[data-testid="stMetric"] {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        padding: 14px 14px 10px 14px;
        border-radius: 14px;
      }
      .block-container { padding-top: 1.2rem; }
      .stTextInput input, .stNumberInput input, .stSelectbox div, .stDateInput input, .stTextArea textarea {
        background: rgba(255,255,255,0.04) !important;
        color: #e6edf3 !important;
        border-radius: 12px !important;
      }
      div[data-testid="stSidebar"] { background: #0a0d12; }
      .tiny { opacity: 0.75; font-size: 0.9rem; }
    </style>
    """,
        unsafe_allow_html=True,
    )

def page_dashboard(conn, df, semester_start: date):
    st.title("📊 Dashboard")
    st.markdown('<div class="tiny">Single-User • Deutsch • Gewichtung • Streak • Ränge</div>', unsafe_allow_html=True)

    last7 = calc_window(df, date.today() - timedelta(days=6))
    last30 = calc_window(df, date.today() - timedelta(days=29))
    sem = calc_window(df, semester_start)
    all_ = calc_window(df, None)

    streak = calc_streak(df)
    rang = rank_for_xp(conn, all_["xp"])

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("🔥 Streak", f"{streak} Tage")
    c2.metric("🏅 Rang", rang)
    c3.metric("📈 Ø% (7 Tage)", f'{last7["avg_prozent"]:.1f}%')
    c4.metric("📅 Tests (30 Tage)", f'{last30["tests"]}')
    c5.metric("⏱️ Minuten (Semester)", f'{sem["minuten"]}')

    st.subheader("Zeiträume")
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Letzte 7 Tage – Ø%", f'{last7["avg_prozent"]:.1f}%')
    t2.metric("Letzte 30 Tage – Ø%", f'{last30["avg_prozent"]:.1f}%')
    t3.metric("Semester – Ø%", f'{sem["avg_prozent"]:.1f}%')
    t4.metric("Gesamt – Ø%", f'{all_["avg_prozent"]:.1f}%')

    st.subheader("Trend (Ø% pro Tag)")
    d = df[df["status"] == "ERLEDIGT"].dropna(subset=["quote"]).copy()
    if d.empty:
        st.info("Noch keine erledigten Tests vorhanden.")
    else:
        d["wq"] = d["quote"] * d["gewicht"].astype(float)
        daily = d.groupby("datum").agg(wq_sum=("wq", "sum"), w_sum=("gewicht", "sum")).reset_index()
        daily["avg_prozent"] = (daily["wq_sum"] / daily["w_sum"] * 100).round(1)
        daily = daily.sort_values("datum")
        st.line_chart(daily.set_index("datum")["avg_prozent"])

    st.subheader("Letzte Einträge")
    show = df.copy()
    if not show.empty:
        show = show[["id", "datum", "modul", "testtyp", "status", "punkte_erreicht", "punkte_max", "minuten", "xp", "fehler"]].head(15)
        st.dataframe(show, use_container_width=True, hide_index=True)
    else:
        st.write("Noch keine Einträge.")

def page_eintragen(conn):
    st.title("➕ Test eintragen")
    st.markdown('<div class="tiny">Schnell-Entry: Ein Eintrag = ein Test</div>', unsafe_allow_html=True)

    modules = pd.read_sql_query("SELECT id, name FROM module WHERE aktiv=1 ORDER BY name", conn)
    testtyps = pd.read_sql_query("SELECT id, name FROM testtyp ORDER BY name", conn)

    with st.form("add_test", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            datum = st.date_input("Datum", value=date.today())
            modul_name = st.selectbox("Modul", modules["name"].tolist())
            status = st.selectbox("Status", ["ERLEDIGT", "VERPASST"], index=0)
        with col2:
            testtyp_name = st.selectbox("Testtyp", testtyps["name"].tolist())
            minuten = st.number_input("Minuten", min_value=0, max_value=600, value=25, step=5)
            fehler = st.text_area("Fehler (Stichworte)", placeholder="z.B. Schema, Frist, Subsumtion", height=80)

        colp1, colp2 = st.columns(2)
        with colp1:
            punkte_erreicht = st.number_input("Punkte erreicht", min_value=0.0, value=0.0, step=1.0)
        with colp2:
            punkte_max = st.number_input("Punkte max", min_value=1.0, value=10.0, step=1.0)

        submitted = st.form_submit_button("Speichern")

    if submitted:
        mid = int(modules.loc[modules["name"] == modul_name, "id"].iloc[0])
        tid = int(testtyps.loc[testtyps["name"] == testtyp_name, "id"].iloc[0])

        if status == "VERPASST":
            punkte_erreicht_db = None
            punkte_max_db = None
            minuten_db = None if minuten == 0 else int(minuten)
        else:
            punkte_erreicht_db = float(punkte_erreicht)
            punkte_max_db = float(punkte_max)
            minuten_db = int(minuten)

        cur = conn.cursor()
        cur.execute(
            """INSERT INTO test(datum, modul_id, testtyp_id, status, punkte_erreicht, punkte_max, minuten, fehler, created_at)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                datum.isoformat(),
                mid,
                tid,
                status,
                punkte_erreicht_db,
                punkte_max_db,
                minuten_db,
                fehler.strip() if fehler else None,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        st.success("Gespeichert ✅")

def page_verlauf(conn, df):
    st.title("📚 Verlauf & Export")
    st.markdown('<div class="tiny">Filter + Export als CSV</div>', unsafe_allow_html=True)

    if df.empty:
        st.info("Noch keine Einträge.")
        return

    modules = ["(Alle)"] + sorted(df["modul"].unique().tolist())
    testtyps = ["(Alle)"] + sorted(df["testtyp"].unique().tolist())
    statuses = ["(Alle)", "ERLEDIGT", "VERPASST"]

    c1, c2, c3 = st.columns(3)
    with c1:
        msel = st.selectbox("Modul", modules)
    with c2:
        tsel = st.selectbox("Testtyp", testtyps)
    with c3:
        ssel = st.selectbox("Status", statuses)

    view = df.copy()
    if msel != "(Alle)":
        view = view[view["modul"] == msel]
    if tsel != "(Alle)":
        view = view[view["testtyp"] == tsel]
    if ssel != "(Alle)":
        view = view[view["status"] == ssel]

    cols = ["id", "datum", "modul", "testtyp", "status", "punkte_erreicht", "punkte_max", "minuten", "quote", "xp", "fehler"]
    view2 = view[cols].copy()
    view2["quote"] = (view2["quote"] * 100).round(1).astype("float").where(view2["quote"].notna(), None)
    view2 = view2.rename(columns={"quote": "quote_%", "punkte_erreicht": "punkte", "punkte_max": "max"})
    st.dataframe(view2, use_container_width=True, hide_index=True)

    csv = view2.to_csv(index=False).encode("utf-8")
    st.download_button("CSV herunterladen", csv, file_name="tracker_export.csv", mime="text/csv")

    st.subheader("Eintrag löschen (vorsichtig)")
    delete_id = st.number_input("Test-ID (siehe Tabelle)", min_value=0, value=0, step=1)
    if st.button("Löschen"):
        if delete_id > 0:
            cur = conn.cursor()
            cur.execute("DELETE FROM test WHERE id=?", (int(delete_id),))
            conn.commit()
            st.success("Gelöscht ✅")
        else:
            st.warning("Bitte eine ID > 0 eingeben.")

def page_settings(conn):
    st.title("⚙️ Einstellungen")
    st.markdown('<div class="tiny">Module, Testtypen, Gewichte, Ränge, Semester</div>', unsafe_allow_html=True)

    cur = conn.cursor()
    sem_str = get_config(cur, "semester_start")
    semester_start = date.fromisoformat(sem_str) if sem_str else date.today().replace(day=1)

    st.subheader("Semesterstart")
    new_sem = st.date_input("Semesterstart (für Semester-Auswertung)", value=semester_start)
    if st.button("Semesterstart speichern"):
        set_config(cur, "semester_start", new_sem.isoformat())
        conn.commit()
        st.success("Gespeichert ✅")

    st.divider()
    st.subheader("Module")
    mods = pd.read_sql_query("SELECT id, name, aktiv FROM module ORDER BY name", conn)
    st.dataframe(mods, use_container_width=True, hide_index=True)

    with st.form("add_mod", clear_on_submit=True):
        new_mod = st.text_input("Neues Modul hinzufügen")
        add = st.form_submit_button("Hinzufügen")
    if add and new_mod.strip():
        try:
            cur.execute("INSERT INTO module(name, aktiv) VALUES (?,1)", (new_mod.strip(),))
            conn.commit()
            st.success("Modul hinzugefügt ✅")
        except sqlite3.IntegrityError:
            st.warning("Modul existiert schon.")

    with st.form("toggle_mod"):
        st.markdown("Modul aktivieren/deaktivieren")
        sel = st.selectbox("Modul", mods["name"].tolist())
        aktiv = st.selectbox("Aktiv?", ["Ja", "Nein"])
        save = st.form_submit_button("Speichern")
    if save:
        cur.execute("UPDATE module SET aktiv=? WHERE name=?", (1 if aktiv == "Ja" else 0, sel))
        conn.commit()
        st.success("Gespeichert ✅")

    st.divider()
    st.subheader("Testtypen (Gewichtung & XP)")
    tt = pd.read_sql_query("SELECT id, name, gewicht, xp_mult FROM testtyp ORDER BY name", conn)
    st.dataframe(tt, use_container_width=True, hide_index=True)

    with st.form("edit_testtyp"):
        sel_tt = st.selectbox("Testtyp wählen", tt["name"].tolist())
        row = tt[tt["name"] == sel_tt].iloc[0]
        new_w = st.number_input("Gewicht", min_value=0.1, max_value=10.0, value=float(row["gewicht"]), step=0.1)
        new_x = st.number_input("XP-Multiplikator", min_value=0.1, max_value=10.0, value=float(row["xp_mult"]), step=0.1)
        save_tt = st.form_submit_button("Speichern")
    if save_tt:
        cur.execute("UPDATE testtyp SET gewicht=?, xp_mult=? WHERE name=?", (float(new_w), float(new_x), sel_tt))
        conn.commit()
        st.success("Gespeichert ✅")

    st.divider()
    st.subheader("Ränge")
    r = pd.read_sql_query("SELECT id, name, xp_min FROM rang ORDER BY xp_min", conn)
    st.dataframe(r, use_container_width=True, hide_index=True)

    with st.form("add_rank", clear_on_submit=True):
        rname = st.text_input("Neuer Rangname")
        xpmin = st.number_input("XP-Minimum", min_value=0, value=0, step=50)
        add_rank = st.form_submit_button("Rang hinzufügen")
    if add_rank and rname.strip():
        try:
            cur.execute("INSERT INTO rang(name, xp_min) VALUES (?,?)", (rname.strip(), int(xpmin)))
            conn.commit()
            st.success("Rang hinzugefügt ✅")
        except sqlite3.IntegrityError:
            st.warning("XP-Minimum existiert schon (muss eindeutig sein).")

def main():
    st.set_page_config(page_title="Study Tracker", page_icon="📘", layout="wide")
    inject_css()
    init_db()

    conn = get_conn()
    cur = conn.cursor()
    sem_str = get_config(cur, "semester_start")
    semester_start = date.fromisoformat(sem_str) if sem_str else date.today().replace(day=1)

    df = fetch_tests(conn)

    with st.sidebar:
        st.title("📘 Study Tracker")
        page = st.radio("Menü", ["Dashboard", "Eintragen", "Verlauf", "Einstellungen"], index=0)
        st.markdown("---")
        st.caption("Single-User • Lokal • Offline-fähig")
        st.caption("XP nach Quote • Gewichtung • Ränge")

    if page == "Dashboard":
        page_dashboard(conn, df, semester_start)
    elif page == "Eintragen":
        page_eintragen(conn)
    elif page == "Verlauf":
        df = fetch_tests(conn)
        page_verlauf(conn, df)
    else:
        page_settings(conn)

    conn.close()

if __name__ == "__main__":
    main()
