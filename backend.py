"""Backend: SQLite persistence + business rules for the Photography Service Management System."""
import csv
import hashlib
import os
import sqlite3
from datetime import datetime, timedelta

STATUSES = ["Pending", "Confirmed", "Completed", "Cancelled"]
TABLES = {
    "clients": ["name", "phone", "email", "address"],
    "packages": ["name", "description", "price", "duration_hours"],
    "photographers": ["name", "phone", "specialty"],
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT);
CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, email TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS packages(id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT,
    price REAL NOT NULL DEFAULT 0, duration_hours REAL NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS photographers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, specialty TEXT);
CREATE TABLE IF NOT EXISTS bookings(
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    package_id INTEGER NOT NULL REFERENCES packages(id),
    photographer_id INTEGER NOT NULL REFERENCES photographers(id),
    event_date TEXT NOT NULL, start_time TEXT NOT NULL, location TEXT,
    status TEXT NOT NULL DEFAULT 'Pending',
    total REAL NOT NULL DEFAULT 0, paid REAL NOT NULL DEFAULT 0);
"""


class ValidationError(Exception):
    pass


def _hash(password):
    return hashlib.sha256(password.encode()).hexdigest()


class Studio:
    def __init__(self, path=None):
        if path is None:
            folder = os.path.join(os.path.expanduser("~"), "PhotoStudio")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "studio.db")
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        self._seed()

    def _seed(self):
        if not self.db.execute("SELECT 1 FROM users").fetchone():
            self.db.execute("INSERT INTO users(username,password_hash) VALUES('admin',?)", (_hash("admin123"),))
        if not self.db.execute("SELECT 1 FROM packages").fetchone():
            self.db.executemany(
                "INSERT INTO packages(name,description,price,duration_hours) VALUES(?,?,?,?)",
                [("Portrait Session", "Studio or outdoor portraits, 20 edited photos", 120, 1),
                 ("Wedding Day", "Full-day coverage, album included", 1500, 8),
                 ("Event Coverage", "Corporate or birthday events", 400, 3)])
            self.db.executemany(
                "INSERT INTO photographers(name,phone,specialty) VALUES(?,?,?)",
                [("Alex Perera", "0771234567", "Weddings"), ("Sam Fernando", "0719876543", "Portraits")])
        self.db.commit()

    # ---------- auth ----------
    def login(self, username, password):
        row = self.db.execute("SELECT 1 FROM users WHERE username=? AND password_hash=?",
                              (username.strip(), _hash(password))).fetchone()
        return row is not None

    # ---------- generic CRUD (clients, packages, photographers) ----------
    def list_rows(self, table, search=""):
        cols = TABLES[table]
        sql, args = f"SELECT * FROM {table}", []
        if search:
            sql += " WHERE " + " OR ".join(f"{c} LIKE ?" for c in cols)
            args = [f"%{search}%"] * len(cols)
        return self.db.execute(sql + " ORDER BY id DESC", args).fetchall()

    def save(self, table, data, row_id=None):
        cols = TABLES[table]
        vals = [str(data.get(c, "")).strip() for c in cols]
        if not vals[0]:
            raise ValidationError("Name is required.")
        if table == "packages":
            try:
                vals[2], vals[3] = float(vals[2]), float(vals[3])
            except ValueError:
                raise ValidationError("Price and duration must be numbers.")
            if vals[2] < 0 or vals[3] <= 0:
                raise ValidationError("Price must be >= 0 and duration > 0.")
        if table == "clients" and vals[2] and "@" not in vals[2]:
            raise ValidationError("Email looks invalid.")
        if row_id is None:
            self.db.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", vals)
        else:
            self.db.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE id=?", vals + [row_id])
        self.db.commit()

    def delete(self, table, row_id):
        try:
            self.db.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
            self.db.commit()
        except sqlite3.IntegrityError:
            self.db.rollback()
            raise ValidationError("This record is used by existing bookings and cannot be deleted.")

    # ---------- bookings ----------
    def list_bookings(self, search="", status="All"):
        sql = """SELECT b.*, c.name AS client, p.name AS package, ph.name AS photographer
                 FROM bookings b JOIN clients c ON c.id=b.client_id
                 JOIN packages p ON p.id=b.package_id
                 JOIN photographers ph ON ph.id=b.photographer_id WHERE 1=1"""
        args = []
        if search:
            sql += " AND (c.name LIKE ? OR p.name LIKE ? OR ph.name LIKE ? OR b.location LIKE ?)"
            args += [f"%{search}%"] * 4
        if status != "All":
            sql += " AND b.status=?"
            args.append(status)
        return self.db.execute(sql + " ORDER BY b.event_date, b.start_time", args).fetchall()

    def save_booking(self, d, booking_id=None):
        try:
            start = datetime.strptime(f"{d['event_date']} {d['start_time']}", "%Y-%m-%d %H:%M")
        except ValueError:
            raise ValidationError("Use date format YYYY-MM-DD and time format HH:MM.")
        if not (d.get("client_id") and d.get("package_id") and d.get("photographer_id")):
            raise ValidationError("Select a client, package and photographer.")
        pkg = self.db.execute("SELECT price,duration_hours FROM packages WHERE id=?", (d["package_id"],)).fetchone()
        try:
            paid = float(d.get("paid") or 0)
        except ValueError:
            raise ValidationError("Paid amount must be a number.")
        if paid < 0 or paid > pkg["price"]:
            raise ValidationError(f"Paid amount must be between 0 and {pkg['price']:.2f}.")
        end = start + timedelta(hours=pkg["duration_hours"])
        if d["status"] != "Cancelled":  # photographer double-booking check
            rows = self.db.execute(
                """SELECT b.event_date, b.start_time, p.duration_hours FROM bookings b
                   JOIN packages p ON p.id=b.package_id
                   WHERE b.photographer_id=? AND b.event_date=? AND b.status!='Cancelled' AND b.id!=?""",
                (d["photographer_id"], d["event_date"], booking_id or 0)).fetchall()
            for r in rows:
                s = datetime.strptime(f"{r['event_date']} {r['start_time']}", "%Y-%m-%d %H:%M")
                if start < s + timedelta(hours=r["duration_hours"]) and s < end:
                    raise ValidationError("This photographer is already booked at that time.")
        vals = [d["client_id"], d["package_id"], d["photographer_id"], d["event_date"], d["start_time"],
                d.get("location", "").strip(), d["status"], pkg["price"], paid]
        if booking_id is None:
            self.db.execute("""INSERT INTO bookings(client_id,package_id,photographer_id,event_date,start_time,
                               location,status,total,paid) VALUES(?,?,?,?,?,?,?,?,?)""", vals)
        else:
            self.db.execute("""UPDATE bookings SET client_id=?,package_id=?,photographer_id=?,event_date=?,
                               start_time=?,location=?,status=?,total=?,paid=? WHERE id=?""", vals + [booking_id])
        self.db.commit()

    def delete_booking(self, booking_id):
        self.db.execute("DELETE FROM bookings WHERE id=?", (booking_id,))
        self.db.commit()

    # ---------- reports ----------
    def stats(self):
        q = lambda s: self.db.execute(s).fetchone()[0]
        revenue = q("SELECT COALESCE(SUM(paid),0) FROM bookings WHERE status!='Cancelled'")
        owed = q("SELECT COALESCE(SUM(total-paid),0) FROM bookings WHERE status IN ('Pending','Confirmed','Completed')")
        return {
            "Clients": q("SELECT COUNT(*) FROM clients"),
            "Total bookings": q("SELECT COUNT(*) FROM bookings"),
            "Upcoming shoots": q("SELECT COUNT(*) FROM bookings WHERE event_date>=date('now') "
                                 "AND status IN ('Pending','Confirmed')"),
            "Revenue collected": f"{revenue:.2f}",
            "Outstanding balance": f"{owed:.2f}",
        }

    def upcoming(self, limit=8):
        return self.db.execute(
            """SELECT b.event_date, b.start_time, c.name AS client, p.name AS package, ph.name AS photographer
               FROM bookings b JOIN clients c ON c.id=b.client_id JOIN packages p ON p.id=b.package_id
               JOIN photographers ph ON ph.id=b.photographer_id
               WHERE b.event_date>=date('now') AND b.status IN ('Pending','Confirmed')
               ORDER BY b.event_date, b.start_time LIMIT ?""", (limit,)).fetchall()

    def export_bookings_csv(self, path):
        rows = self.list_bookings()
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["ID", "Client", "Package", "Photographer", "Date", "Time", "Location",
                        "Status", "Total", "Paid", "Balance"])
            for r in rows:
                w.writerow([r["id"], r["client"], r["package"], r["photographer"], r["event_date"],
                            r["start_time"], r["location"], r["status"], r["total"], r["paid"],
                            r["total"] - r["paid"]])
        return len(rows)
