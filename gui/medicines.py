"""'My Medicines' page for patients (FR-02): add a medicine, list, search and filter."""
from datetime import date

import customtkinter as ctk

from modules.medication import STATUSES, add_medicine, get_medicines
from modules.user_store import StoreUnavailable

GREEN, RED, MUTED = "#00675F", "#96382E", "gray50"
STATUS_COLORS = {"Active": GREEN, "Upcoming": "#0B5974", "Finished": "gray50"}
COLUMNS = (("Medicine", 190), ("Dosage", 110), ("Times", 130),
           ("Start", 95), ("End", 95), ("Status", 85))


def build_medicines_page(page, store, identity):
    """Fill an empty dashboard page frame with the medicine form and list."""
    # ---- add form ----
    form = ctk.CTkFrame(page)
    form.pack(fill="x", padx=20, pady=(0, 10))
    ctk.CTkLabel(form, text="Add a medicine", font=("Arial", 16, "bold")).grid(
        row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 4))

    fields = {}
    layout = [("Name", "e.g. Panadol", 1, 0), ("Dosage", "e.g. 500 mg", 1, 1),
              ("Times (24h)", "e.g. 08:00, 20:00", 1, 2),
              ("Start date", "YYYY-MM-DD", 3, 0), ("End date (optional)", "YYYY-MM-DD", 3, 1),
              ("Instructions (optional)", "e.g. after food", 3, 2)]
    for label, hint, row, col in layout:
        ctk.CTkLabel(form, text=label).grid(row=row, column=col, sticky="w", padx=12)
        entry = ctk.CTkEntry(form, placeholder_text=hint, width=200)
        entry.grid(row=row + 1, column=col, sticky="ew", padx=12, pady=(0, 8))
        fields[label] = entry
    fields["Start date"].insert(0, date.today().isoformat())
    for col in range(3):
        form.grid_columnconfigure(col, weight=1)

    message = ctk.CTkLabel(form, text="", wraplength=600, justify="left")
    message.grid(row=5, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 10))

    def save():
        values = [fields[label].get() for label, *_ in layout]
        try:
            add_medicine(store, identity.id, *values)
        except (ValueError, PermissionError) as error:
            message.configure(text=str(error), text_color=RED)
            return
        except StoreUnavailable:
            message.configure(text="Could not save. The database is unavailable.", text_color=RED)
            return
        for label in ("Name", "Dosage", "Times (24h)", "End date (optional)", "Instructions (optional)"):
            fields[label].delete(0, "end")
        message.configure(text=f"Saved {values[0].strip()}.", text_color=GREEN)
        fields["Name"].focus_set()
        refresh()

    ctk.CTkButton(form, text="Add medicine", command=save).grid(
        row=5, column=2, sticky="e", padx=12, pady=(0, 10))

    # ---- search and filter ----
    tools = ctk.CTkFrame(page, fg_color="transparent")
    tools.pack(fill="x", padx=20, pady=(0, 6))
    search = ctk.CTkEntry(tools, placeholder_text="Search by name or dosage", width=280)
    search.pack(side="left")
    status = ctk.CTkSegmentedButton(tools, values=list(STATUSES), command=lambda _: refresh())
    status.set("All")
    status.pack(side="left", padx=12)
    count = ctk.CTkLabel(tools, text="", text_color=MUTED)
    count.pack(side="right")
    search.bind("<KeyRelease>", lambda _: refresh())

    # ---- list ----
    table = ctk.CTkScrollableFrame(page)
    table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def cell(row, col, text, **style):
        ctk.CTkLabel(table, text=text, width=COLUMNS[col][1], anchor="w",
                     wraplength=COLUMNS[col][1] - 8, justify="left", **style).grid(
            row=row, column=col, sticky="w", padx=6, pady=3)

    def refresh():
        for child in table.winfo_children():
            child.destroy()
        for col, (title, _) in enumerate(COLUMNS):
            cell(0, col, title, font=("Arial", 13, "bold"))
        try:
            medicines = get_medicines(store, identity.id, search.get(), status.get())
        except (PermissionError, StoreUnavailable) as error:
            cell(1, 0, str(error) if isinstance(error, PermissionError) else "Database unavailable.")
            return
        for row, med in enumerate(medicines, start=1):
            name = med.name + (f"\n{med.instructions}" if med.instructions else "")
            cell(row, 0, name)
            cell(row, 1, med.dosage)
            cell(row, 2, ", ".join(med.times))
            cell(row, 3, med.start_date)
            cell(row, 4, med.end_date or "Ongoing")
            state = med.status()
            cell(row, 5, state, text_color=STATUS_COLORS[state])
        if not medicines:
            filtered = search.get().strip() or status.get() != "All"
            cell(1, 0, "No medicines match." if filtered else "No medicines yet. Add one above.",
                 text_color=MUTED)
        count.configure(text=f"{len(medicines)} shown")

    refresh()
