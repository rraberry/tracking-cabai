import streamlit as st
import sqlite3
from datetime import datetime
import hashlib
import pandas as pd

DB_PATH = "cabai_tracking.db"

STATUSES = [
    "Dibuat",
    "Dijemput dari Petani",
    "Dalam Perjalanan",
    "Tiba di Pasar",
    "Diterima",
    "Batal",
]

def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def db():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    con = db()
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS shipments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tracking_code TEXT UNIQUE NOT NULL,
        created_at TEXT NOT NULL,
        created_by TEXT NOT NULL,

        petani_name TEXT NOT NULL,
        distributor_name TEXT NOT NULL,
        penerima_name TEXT NOT NULL,

        origin TEXT NOT NULL,
        destination TEXT NOT NULL,

        qty_kg REAL NOT NULL,
        eta TEXT,
        current_status TEXT NOT NULL DEFAULT 'Dibuat'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tracking_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tracking_code TEXT NOT NULL,
        ts TEXT NOT NULL,
        status TEXT NOT NULL,
        location_text TEXT NOT NULL,
        lat REAL,
        lon REAL,
        note TEXT,
        updated_by TEXT NOT NULL
    )
    """)

    con.commit()
    con.close()

def seed_default_users():
    defaults = [
        ("admin", "admin123", "admin"),
        ("petani1", "petani123", "petani"),
        ("distrib1", "distrib123", "distributor"),
        ("penerima1", "penerima123", "penerima"),
    ]
    con = db()
    cur = con.cursor()
    for u, p, r in defaults:
        cur.execute("SELECT username FROM users WHERE username=?", (u,))
        if cur.fetchone() is None:
            cur.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (u, sha256(p), r),
            )
    con.commit()
    con.close()

def auth(username: str, password: str):
    con = db()
    cur = con.cursor()
    cur.execute("SELECT username, password_hash, role FROM users WHERE username=?", (username,))
    row = cur.fetchone()
    con.close()
    if not row:
        return None
    if sha256(password) != row[1]:
        return None
    return {"username": row[0], "role": row[2]}

def create_shipment(data: dict):
    con = db()
    cur = con.cursor()
    cur.execute("""
        INSERT INTO shipments (
            tracking_code, created_at, created_by,
            petani_name, distributor_name, penerima_name,
            origin, destination, qty_kg, eta, current_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data["tracking_code"],
        data["created_at"],
        data["created_by"],
        data["petani_name"],
        data["distributor_name"],
        data["penerima_name"],
        data["origin"],
        data["destination"],
        data["qty_kg"],
        data["eta"],
        "Dibuat",
    ))
    con.commit()
    con.close()

def add_event(tracking_code: str, status: str, location_text: str, lat, lon, note: str, updated_by: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT INTO tracking_events (tracking_code, ts, status, location_text, lat, lon, note, updated_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (tracking_code, ts, status, location_text, lat, lon, note, updated_by))

    cur.execute("UPDATE shipments SET current_status=? WHERE tracking_code=?", (status, tracking_code))
    con.commit()
    con.close()

def get_shipment(tracking_code: str):
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT tracking_code, created_at, created_by, petani_name, distributor_name, penerima_name,
               origin, destination, qty_kg, eta, current_status
        FROM shipments WHERE tracking_code=?
    """, (tracking_code,))
    row = cur.fetchone()
    con.close()
    if not row:
        return None
    keys = ["tracking_code","created_at","created_by","petani_name","distributor_name","penerima_name",
            "origin","destination","qty_kg","eta","current_status"]
    return dict(zip(keys, row))

def get_events(tracking_code: str):
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT ts, status, location_text, lat, lon, note, updated_by
        FROM tracking_events
        WHERE tracking_code=?
        ORDER BY datetime(ts) ASC, id ASC
    """, (tracking_code,))
    rows = cur.fetchall()
    con.close()
    return rows

def list_shipments():
    con = db()
    cur = con.cursor()
    cur.execute("""
        SELECT tracking_code, created_at, petani_name, distributor_name, penerima_name,
               origin, destination, qty_kg, eta, current_status
        FROM shipments
        ORDER BY id DESC
    """)
    rows = cur.fetchall()
    con.close()
    cols = ["tracking_code","created_at","petani","distributor","penerima","origin","destination","qty_kg","eta","status"]
    return pd.DataFrame(rows, columns=cols)

def can_create(role: str) -> bool:
    return role in ["admin", "petani"]

def can_update(role: str) -> bool:
    return role in ["admin", "distributor"]

st.set_page_config(page_title="Tracking Pengiriman Cabai", page_icon="🌶️", layout="wide")
init_db()
seed_default_users()

if "user" not in st.session_state:
    st.session_state.user = None

st.title("🌶️ Sistem Tracking Pengiriman Cabai ke Pasar Tradisional")

with st.sidebar:
    st.header("Login")
    if st.session_state.user is None:
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.button("Masuk"):
            user = auth(u.strip(), p)
            if user:
                st.session_state.user = user
                st.success(f"Login berhasil sebagai: {user['username']} ({user['role']})")
                st.rerun()
            else:
                st.error("Username / password salah.")
        st.caption("Akun default:\n- admin/admin123\n- petani1/petani123\n- distrib1/distrib123\n- penerima1/penerima123")
    else:
        st.write(f"👤 **{st.session_state.user['username']}**")
        st.write(f"Role: **{st.session_state.user['role']}**")
        if st.button("Keluar"):
            st.session_state.user = None
            st.rerun()

def track_ui():
    st.subheader("🔎 Lacak Pengiriman")
    code = st.text_input("Masukkan Kode Resi / Tracking Code", placeholder="CABAI-2026-0001").strip().upper()
    if st.button("Cari", type="primary"):
        if not code:
            st.warning("Isi tracking code dulu.")
            return
        shp = get_shipment(code)
        if not shp:
            st.error("Tracking code tidak ditemukan.")
            return

        left, right = st.columns([1, 1])
        with left:
            st.markdown("### Ringkasan")
            st.write(f"**Kode:** {shp['tracking_code']}")
            st.write(f"**Status saat ini:** {shp['current_status']}")
            st.write(f"**Asal:** {shp['origin']}")
            st.write(f"**Tujuan:** {shp['destination']}")
            st.write(f"**Qty (kg):** {shp['qty_kg']}")
            st.write(f"**ETA:** {shp['eta'] or '-'}")
            st.write(f"**Petani:** {shp['petani_name']}")
            st.write(f"**Distributor:** {shp['distributor_name']}")
            st.write(f"**Penerima:** {shp['penerima_name']}")

        events = get_events(code)
        with right:
            st.markdown("### Riwayat Status")
            if not events:
                st.info("Belum ada update status.")
            else:
                df = pd.DataFrame(events, columns=["Waktu","Status","Lokasi","Lat","Lon","Catatan","Diupdate oleh"])
                st.dataframe(df, use_container_width=True)

                map_df = df.dropna(subset=["Lat","Lon"])
                if not map_df.empty:
                    st.markdown("### Peta")
                    st.map(map_df.rename(columns={"Lat":"lat","Lon":"lon"})[["lat","lon"]])

def dashboard_ui():
    st.subheader("📋 Dashboard")
    df = list_shipments()
    if df.empty:
        st.info("Belum ada data pengiriman.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Pengiriman", int(df.shape[0]))
    c2.metric("Dalam Perjalanan", int((df["status"] == "Dalam Perjalanan").sum()))
    c3.metric("Tiba/Diterima", int(df["status"].isin(["Tiba di Pasar","Diterima"]).sum()))
    st.dataframe(df, use_container_width=True)

def create_ui(user):
    st.subheader("➕ Buat Pengiriman")
    if not can_create(user["role"]):
        st.warning("Tidak punya akses membuat pengiriman (hanya admin/petani).")
        return

    with st.form("create_form"):
        tracking_code = st.text_input("Tracking Code", placeholder="CABAI-2026-0001").strip().upper()
        petani_name = st.text_input("Nama Petani", value="Petani A")
        distributor_name = st.text_input("Nama Distributor/Pengirim", value="Distributor A")
        penerima_name = st.text_input("Nama Penerima (Pasar/Toko)", value="Pasar Tradisional X")
        origin = st.text_input("Lokasi Asal", value="Kebun Cabai - Desa ...")
        destination = st.text_input("Lokasi Tujuan", value="Pasar Tradisional ...")
        qty_kg = st.number_input("Jumlah (kg)", min_value=0.1, value=10.0, step=0.5)
        eta = st.text_input("ETA (opsional)", placeholder="2026-01-19 15:00")
        submitted = st.form_submit_button("Simpan", type="primary")

    if submitted:
        if not tracking_code:
            st.error("Tracking code wajib diisi.")
            return
        try:
            create_shipment({
                "tracking_code": tracking_code,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "created_by": user["username"],
                "petani_name": petani_name,
                "distributor_name": distributor_name,
                "penerima_name": penerima_name,
                "origin": origin,
                "destination": destination,
                "qty_kg": float(qty_kg),
                "eta": eta.strip() if eta else None,
            })
            add_event(tracking_code, "Dibuat", origin, None, None, "Pengiriman dibuat.", user["username"])
            st.success(f"Berhasil dibuat. Kode: {tracking_code}")
        except sqlite3.IntegrityError:
            st.error("Tracking code sudah ada. Pakai yang lain.")

def update_ui(user):
    st.subheader("🛰️ Update Status")
    if not can_update(user["role"]):
        st.warning("Tidak punya akses update (hanya admin/distributor).")
        return

    code = st.text_input("Tracking Code", placeholder="CABAI-2026-0001").strip().upper()
    shp = get_shipment(code) if code else None
    if code and not shp:
        st.error("Tracking code tidak ditemukan.")
        return

    if shp:
        st.info(f"Status sekarang: **{shp['current_status']}** | {shp['origin']} → {shp['destination']}")

    with st.form("update_form"):
        status = st.selectbox("Status Baru", STATUSES, index=2)
        location_text = st.text_input("Lokasi (teks)", placeholder="Contoh: Jalan Raya ...")
        colA, colB = st.columns(2)
        with colA:
            lat = st.text_input("Latitude (opsional)", placeholder="-6.2")
        with colB:
            lon = st.text_input("Longitude (opsional)", placeholder="106.8")
        note = st.text_area("Catatan (opsional)", placeholder="Contoh: macet, hujan, dll.")
        submitted = st.form_submit_button("Update", type="primary")

    if submitted:
        if not code:
            st.error("Tracking code wajib diisi.")
            return
        if not location_text.strip():
            st.error("Lokasi wajib diisi.")
            return

        lat_f = None
        lon_f = None
        try:
            if lat.strip() and lon.strip():
                lat_f = float(lat)
                lon_f = float(lon)
        except ValueError:
            st.error("Latitude/Longitude harus angka. Kalau nggak ada, kosongkan.")
            return

        add_event(code, status, location_text.strip(), lat_f, lon_f, note.strip() if note else None, user["username"])
        st.success("Update berhasil.")

def report_ui():
    st.subheader("📈 Laporan")
    df = list_shipments()
    if df.empty:
        st.info("Belum ada data.")
        return
    status_filter = st.multiselect("Filter Status", options=sorted(df["status"].unique().tolist()))
    if status_filter:
        df = df[df["status"].isin(status_filter)]
    st.dataframe(df, use_container_width=True)
    st.download_button(
        "Download CSV",
        df.to_csv(index=False).encode("utf-8"),
        file_name="laporan_distribusi_cabai.csv",
        mime="text/csv",
    )

if st.session_state.user is None:
    track_ui()
else:
    role = st.session_state.user["role"]

    # Menu berdasarkan role
    if role == "admin":
        menu = ["Dashboard", "Buat Pengiriman", "Update Status", "Lacak", "Laporan"]
    elif role == "petani":
        menu = ["Dashboard", "Buat Pengiriman", "Lacak"]
    elif role == "distributor":
        menu = ["Dashboard", "Update Status", "Lacak"]
    else:  # penerima
        menu = ["Dashboard", "Lacak"]

    tabs = st.tabs(menu)

    # Render isi tab sesuai menu yang ada
    for i, name in enumerate(menu):
        with tabs[i]:
            if name == "Dashboard":
                dashboard_ui()
            elif name == "Buat Pengiriman":
                create_ui(st.session_state.user)
            elif name == "Update Status":
                update_ui(st.session_state.user)
            elif name == "Lacak":
                track_ui()
            elif name == "Laporan":
                report_ui()
