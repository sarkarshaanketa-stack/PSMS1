"""Frontend: Tkinter desktop UI for the Photography Service Management System."""
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from backend import STATUSES, TABLES, Studio, ValidationError

TITLES = {"name": "Name", "phone": "Phone", "email": "Email", "address": "Address",
          "description": "Description", "price": "Price", "duration_hours": "Duration (hrs)",
          "specialty": "Specialty"}


def guarded(fn):
    """Show backend validation errors as dialogs instead of crashing."""
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ValidationError as e:
            messagebox.showwarning("Check your input", str(e))
    return wrapper


class CrudTab(ttk.Frame):
    """Reusable list + form tab for clients, packages and photographers."""

    def __init__(self, master, studio, table, changed):
        super().__init__(master, padding=8)
        self.s, self.t, self.changed, self.fields = studio, table, changed, TABLES[table]
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Search:").pack(side="left")
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(top, textvariable=self.q, width=30).pack(side="left", padx=6)
        self.tree = ttk.Treeview(self, columns=self.fields, show="headings", height=10)
        for f in self.fields:
            self.tree.heading(f, text=TITLES[f])
            self.tree.column(f, width=140)
        self.tree.pack(fill="both", expand=True, pady=8)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        form = ttk.LabelFrame(self, text="Details", padding=8)
        form.pack(fill="x")
        self.vars = {}
        for i, f in enumerate(self.fields):
            ttk.Label(form, text=TITLES[f]).grid(row=i // 2, column=(i % 2) * 2, sticky="e", padx=4, pady=3)
            self.vars[f] = tk.StringVar()
            ttk.Entry(form, textvariable=self.vars[f], width=32).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=4)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        for text, cmd in [("Add", self.add), ("Update", self.update), ("Delete", self.delete), ("Clear", self.clear)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=3)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for r in self.s.list_rows(self.t, self.q.get()):
            self.tree.insert("", "end", iid=str(r["id"]), values=[r[f] for f in self.fields])

    def pick(self, _=None):
        sel = self.tree.selection()
        if sel:
            for f, v in zip(self.fields, self.tree.item(sel[0], "values")):
                self.vars[f].set(v)

    def _data(self):
        return {f: v.get() for f, v in self.vars.items()}

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select a row", "Select a record in the table first.")
            return None
        return int(sel[0])

    def _done(self):
        self.refresh()
        self.clear()
        self.changed()

    @guarded
    def add(self):
        self.s.save(self.t, self._data())
        self._done()

    @guarded
    def update(self):
        rid = self._selected()
        if rid:
            self.s.save(self.t, self._data(), rid)
            self._done()

    @guarded
    def delete(self):
        rid = self._selected()
        if rid and messagebox.askyesno("Confirm", "Delete this record?"):
            self.s.delete(self.t, rid)
            self._done()

    def clear(self):
        for v in self.vars.values():
            v.set("")
        self.tree.selection_remove(*self.tree.selection())


class BookingsTab(ttk.Frame):
    COLS = [("id", "ID", 40), ("client", "Client", 120), ("package", "Package", 120),
            ("photographer", "Photographer", 120), ("event_date", "Date", 90), ("start_time", "Time", 60),
            ("location", "Location", 120), ("status", "Status", 80), ("total", "Total", 70), ("paid", "Paid", 70)]

    def __init__(self, master, studio, changed):
        super().__init__(master, padding=8)
        self.s, self.changed, self.rows = studio, changed, {}
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Search:").pack(side="left")
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *_: self.refresh())
        ttk.Entry(top, textvariable=self.q, width=24).pack(side="left", padx=6)
        self.flt = tk.StringVar(value="All")
        cb = ttk.Combobox(top, textvariable=self.flt, values=["All"] + STATUSES, state="readonly", width=12)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        ttk.Button(top, text="Export CSV", command=self.export).pack(side="right")
        self.tree = ttk.Treeview(self, columns=[c[0] for c in self.COLS], show="headings", height=9)
        for key, title, w in self.COLS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=w)
        self.tree.pack(fill="both", expand=True, pady=8)
        self.tree.bind("<<TreeviewSelect>>", self.pick)

        form = ttk.LabelFrame(self, text="Booking details", padding=8)
        form.pack(fill="x")
        self.v = {k: tk.StringVar() for k in
                  ["client", "package", "photographer", "event_date", "start_time", "location", "status", "paid"]}
        self.combos = {}
        spec = [("client", "Client", 0, 0), ("package", "Package", 0, 2), ("photographer", "Photographer", 1, 0),
                ("status", "Status", 1, 2), ("event_date", "Date (YYYY-MM-DD)", 2, 0),
                ("start_time", "Start (HH:MM)", 2, 2), ("location", "Location", 3, 0), ("paid", "Paid amount", 3, 2)]
        for key, label, r, c in spec:
            ttk.Label(form, text=label).grid(row=r, column=c, sticky="e", padx=4, pady=3)
            if key in ("client", "package", "photographer", "status"):
                w = ttk.Combobox(form, textvariable=self.v[key], state="readonly", width=30)
                self.combos[key] = w
            else:
                w = ttk.Entry(form, textvariable=self.v[key], width=33)
            w.grid(row=r, column=c + 1, padx=4)
        self.combos["status"]["values"] = STATUSES
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        for text, cmd in [("Add", self.add), ("Update", self.update), ("Delete", self.delete), ("Clear", self.clear)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=3)
        self.clear()
        self.refresh_lookups()
        self.refresh()

    def refresh_lookups(self):
        for key, table in [("client", "clients"), ("package", "packages"), ("photographer", "photographers")]:
            self.combos[key]["values"] = [f"{r['id']} - {r['name']}" for r in self.s.list_rows(table)]

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for r in self.s.list_bookings(self.q.get(), self.flt.get()):
            self.rows[r["id"]] = r
            self.tree.insert("", "end", iid=str(r["id"]),
                             values=[f"{r[k]:.2f}" if k in ("total", "paid") else r[k] for k, _, _ in self.COLS])

    def pick(self, _=None):
        sel = self.tree.selection()
        if not sel:
            return
        r = self.rows[int(sel[0])]
        self.v["client"].set(f"{r['client_id']} - {r['client']}")
        self.v["package"].set(f"{r['package_id']} - {r['package']}")
        self.v["photographer"].set(f"{r['photographer_id']} - {r['photographer']}")
        for k in ("event_date", "start_time", "location", "status", "paid"):
            self.v[k].set(r[k])

    def _data(self):
        pid = lambda k: int(self.v[k].get().split(" - ")[0]) if self.v[k].get() else None
        return {"client_id": pid("client"), "package_id": pid("package"), "photographer_id": pid("photographer"),
                "event_date": self.v["event_date"].get().strip(), "start_time": self.v["start_time"].get().strip(),
                "location": self.v["location"].get(), "status": self.v["status"].get(), "paid": self.v["paid"].get()}

    def _done(self):
        self.refresh()
        self.clear()
        self.changed()

    @guarded
    def add(self):
        self.s.save_booking(self._data())
        self._done()

    @guarded
    def update(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("Select a row", "Select a booking first.")
        self.s.save_booking(self._data(), int(sel[0]))
        self._done()

    def delete(self):
        sel = self.tree.selection()
        if sel and messagebox.askyesno("Confirm", "Delete this booking?"):
            self.s.delete_booking(int(sel[0]))
            self._done()

    def clear(self):
        for k, v in self.v.items():
            v.set("")
        self.v["status"].set("Pending")
        self.v["paid"].set("0")
        self.v["event_date"].set(date.today().isoformat())
        self.v["start_time"].set("10:00")
        self.tree.selection_remove(*self.tree.selection())

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="bookings.csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = self.s.export_bookings_csv(path)
            messagebox.showinfo("Exported", f"{n} bookings saved to\n{path}")


class Dashboard(ttk.Frame):
    def __init__(self, master, studio):
        super().__init__(master, padding=12)
        self.s = studio
        self.cards = ttk.Frame(self)
        self.cards.pack(fill="x")
        ttk.Label(self, text="Upcoming shoots", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 4))
        cols = ("event_date", "start_time", "client", "package", "photographer")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=8)
        for c, t in zip(cols, ["Date", "Time", "Client", "Package", "Photographer"]):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=130)
        self.tree.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self):
        for w in self.cards.winfo_children():
            w.destroy()
        for i, (k, v) in enumerate(self.s.stats().items()):
            box = ttk.LabelFrame(self.cards, text=k, padding=10)
            box.grid(row=0, column=i, padx=5, sticky="nsew")
            ttk.Label(box, text=str(v), font=("Segoe UI", 16, "bold")).pack()
        self.tree.delete(*self.tree.get_children())
        for r in self.s.upcoming():
            self.tree.insert("", "end", values=[r[c] for c in self.tree["columns"]])


class App(tk.Tk):
    def __init__(self, studio):
        super().__init__()
        self.title("Photography Service Management System")
        self.geometry("1050x640")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.dash = Dashboard(nb, studio)
        self.bookings = BookingsTab(nb, studio, self.on_change)
        tabs = [("Dashboard", self.dash), ("Bookings", self.bookings),
                ("Clients", CrudTab(nb, studio, "clients", self.on_change)),
                ("Packages", CrudTab(nb, studio, "packages", self.on_change)),
                ("Photographers", CrudTab(nb, studio, "photographers", self.on_change))]
        for title, tab in tabs:
            nb.add(tab, text=title)
        nb.bind("<<NotebookTabChanged>>", lambda _: self.on_change())

    def on_change(self):
        self.dash.refresh()
        self.bookings.refresh_lookups()


class Login(tk.Tk):
    def __init__(self, studio):
        super().__init__()
        self.s, self.ok = studio, False
        self.title("Studio Login")
        self.geometry("320x190")
        self.resizable(False, False)
        f = ttk.Frame(self, padding=20)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Photography Studio", font=("Segoe UI", 14, "bold")).grid(columnspan=2, pady=(0, 12))
        self.u, self.p = tk.StringVar(value="admin"), tk.StringVar()
        ttk.Label(f, text="Username").grid(row=1, column=0, sticky="e")
        ttk.Entry(f, textvariable=self.u).grid(row=1, column=1, pady=3)
        ttk.Label(f, text="Password").grid(row=2, column=0, sticky="e")
        e = ttk.Entry(f, textvariable=self.p, show="*")
        e.grid(row=2, column=1, pady=3)
        e.focus()
        ttk.Button(f, text="Login", command=self.go).grid(columnspan=2, pady=12)
        self.bind("<Return>", lambda _: self.go())

    def go(self):
        if self.s.login(self.u.get(), self.p.get()):
            self.ok = True
            self.destroy()
        else:
            messagebox.showerror("Login failed", "Invalid username or password.")


if __name__ == "__main__":
    studio = Studio()
    login = Login(studio)
    login.mainloop()
    if login.ok:
        App(studio).mainloop()
