import os

import psycopg2
import psycopg2.extras

# DATABASE_URL Environment Variable'dan olinadi
# Masalan: postgresql://user:parol@host.neon.tech/restoran?sslmode=require
DATABASE_URL = os.environ.get("DATABASE_URL")


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS halls (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS tables (
            id SERIAL PRIMARY KEY,
            hall_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            seats INTEGER DEFAULT 4,
            FOREIGN KEY (hall_id) REFERENCES halls(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id SERIAL PRIMARY KEY,
            table_id INTEGER NOT NULL,
            user_id BIGINT NOT NULL,
            user_name TEXT,
            phone TEXT,
            date TEXT NOT NULL,
            time_start TEXT NOT NULL,
            duration INTEGER DEFAULT 2,
            preorder TEXT,
            status TEXT DEFAULT 'active',
            kitchen_status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (table_id) REFERENCES tables(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS dishes (
            id SERIAL PRIMARY KEY,
            category TEXT NOT NULL DEFAULT 'Asosiy taomlar',
            name TEXT NOT NULL,
            price TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT PRIMARY KEY,
            lang TEXT DEFAULT 'uz'
        )
    """)

    conn.commit()
    cur.close()
    conn.close()


def get_conn():
    return psycopg2.connect(
        DATABASE_URL,
        cursor_factory=psycopg2.extras.RealDictCursor,
    )


# ---------- FOYDALANUVCHI TILI ----------
def set_user_lang(user_id: int, lang: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO users(user_id, lang) VALUES (%s, %s)
           ON CONFLICT (user_id) DO UPDATE SET lang = EXCLUDED.lang""",
        (user_id, lang),
    )
    conn.commit()
    cur.close()
    conn.close()


def get_user_lang(user_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT lang FROM users WHERE user_id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row["lang"] if row else None


# ---------- ZALLAR ----------
def add_hall(name: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO halls(name) VALUES (%s) RETURNING id", (name,))
    hid = cur.fetchone()["id"]
    conn.commit()
    cur.close()
    conn.close()
    return hid


def get_halls():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM halls ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def delete_hall(hall_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM tables WHERE hall_id = %s", (hall_id,))
    cur.execute("DELETE FROM halls WHERE id = %s", (hall_id,))
    conn.commit()
    cur.close()
    conn.close()


# ---------- STOLLAR ----------
def add_table(hall_id: int, name: str, seats: int = 4) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tables(hall_id, name, seats) VALUES (%s, %s, %s) RETURNING id",
        (hall_id, name, seats),
    )
    tid = cur.fetchone()["id"]
    conn.commit()
    cur.close()
    conn.close()
    return tid


def get_tables(hall_id=None):
    conn = get_conn()
    cur = conn.cursor()
    if hall_id:
        cur.execute("SELECT * FROM tables WHERE hall_id = %s ORDER BY id", (hall_id,))
    else:
        cur.execute("SELECT * FROM tables ORDER BY hall_id, id")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def delete_table(table_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM bookings WHERE table_id = %s", (table_id,))
    cur.execute("DELETE FROM tables WHERE id = %s", (table_id,))
    conn.commit()
    cur.close()
    conn.close()


# ---------- MENYU (OVQATLAR) ----------
def add_dish(name: str, price: str = "", category: str = "Asosiy taomlar") -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO dishes(category, name, price) VALUES (%s, %s, %s) RETURNING id",
        (category, name, price),
    )
    did = cur.fetchone()["id"]
    conn.commit()
    cur.close()
    conn.close()
    return did


def get_dishes():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM dishes ORDER BY category, id")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def get_categories():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT category FROM dishes ORDER BY category")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [r["category"] for r in rows]


def delete_dish(dish_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM dishes WHERE id = %s", (dish_id,))
    conn.commit()
    cur.close()
    conn.close()


# ---------- VAQT TEKSHIRUVI ----------
def time_to_minutes(t: str) -> int:
    try:
        h, m = map(int, t.strip().split(":"))
        return h * 60 + m
    except Exception:
        return 0


def is_table_free(table_id: int, date: str, time_start: str, duration: int) -> bool:
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT time_start, duration FROM bookings WHERE table_id = %s AND date = %s AND status = 'active'",
            (table_id, date),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()

        new_start = time_to_minutes(time_start)
        new_end = new_start + int(duration) * 60

        for r in rows:
            old_start = time_to_minutes(r["time_start"])
            old_dur = r["duration"] if r["duration"] else 2
            old_end = old_start + int(old_dur) * 60

            if new_start < old_end and old_start < new_end:
                return False
        return True
    except Exception as e:
        print("is_table_free xatosi:", e)
        return True


# ---------- BRON YARATISH ----------
def create_booking(
    table_id: int,
    user_id: int,
    user_name: str,
    phone: str,
    date: str,
    time_start: str,
    duration: int,
    preorder: str,
) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO bookings(table_id, user_id, user_name, phone, date, time_start, duration, preorder)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (table_id, user_id, user_name, phone, date, time_start, duration, preorder),
    )
    bid = cur.fetchone()["id"]
    conn.commit()
    cur.close()
    conn.close()
    return bid


def get_bookings_by_date(date: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """SELECT b.*, t.name AS table_name, h.name AS hall_name
           FROM bookings b
           JOIN tables t ON b.table_id = t.id
           JOIN halls h ON t.hall_id = h.id
           WHERE b.date = %s AND b.status = 'active'
           ORDER BY b.time_start""",
        (date,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def get_all_active_bookings():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """SELECT b.*, t.name AS table_name, h.name AS hall_name
           FROM bookings b
           JOIN tables t ON b.table_id = t.id
           JOIN halls h ON t.hall_id = h.id
           WHERE b.status = 'active'
           ORDER BY b.date, b.time_start"""
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def get_user_bookings(user_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """SELECT b.*, t.name AS table_name, h.name AS hall_name
           FROM bookings b
           JOIN tables t ON b.table_id = t.id
           JOIN halls h ON t.hall_id = h.id
           WHERE b.user_id = %s AND b.status = 'active'
           ORDER BY b.date, b.time_start""",
        (user_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def cancel_booking(booking_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE bookings SET status = 'cancelled' WHERE id = %s", (booking_id,))
    conn.commit()
    cur.close()
    conn.close()


def update_kitchen_status(booking_id: int, status: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE bookings SET kitchen_status = %s WHERE id = %s",
        (status, booking_id),
    )
    conn.commit()
    cur.close()
    conn.close()


def get_booking(booking_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """SELECT b.*, t.name AS table_name, h.name AS hall_name
           FROM bookings b
           JOIN tables t ON b.table_id = t.id
           JOIN halls h ON t.hall_id = h.id
           WHERE b.id = %s""",
        (booking_id,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row

