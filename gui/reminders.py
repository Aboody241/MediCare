"""Dose reminders for patients (FR-03): the 'Reminders' page and the pop-up when a dose is due."""
from datetime import datetime, timedelta

import customtkinter as ctk

from modules.reminders import SNOOZE_MINUTES, log_dose, todays_doses
from modules.user_store import StoreUnavailable

GREEN, RED, BLUE, MUTED = "#00675F", "#96382E", "#0B5974", "gray50"
CHECK_EVERY_MS = 30_000
LABELS = {"taken": ("Taken", GREEN), "skipped": ("Skipped", RED),
          "due": ("Due now", BLUE), "upcoming": ("Later today", MUTED)}


class Reminders:
    """Checks for due doses every 30 seconds while the patient is signed in."""

    def __init__(self, app, page, store, identity):
        self.app, self.page, self.store, self.identity = app, page, store, identity
        self.snoozed = {}      # dose key -> time to show it again
        self.popup = None
        self.job = None
        self.build_page()
        self.refresh()

    # ---- shared ----

    def stop(self):
        if self.job:
            self.app.after_cancel(self.job)
            self.job = None

    def refresh(self):
        """Redraw the page and show, update or close the pop-up. Runs again in 30 seconds."""
        self.stop()
        if not self.page.winfo_exists():
            return  # signed out: the dashboard was cleared, so stop checking
        now = datetime.now()
        try:
            doses = todays_doses(self.store, self.identity.id, now)
        except (PermissionError, StoreUnavailable):
            doses = None
        self.fill_page(doses)
        waiting = [d for d in doses or [] if d.status == "due" and self.snoozed.get(d.key, now) <= now]
        if waiting:
            self.show_popup(waiting)
        elif self.popup_open():
            self.popup.destroy()
        self.job = self.app.after(CHECK_EVERY_MS, self.refresh)

    def log(self, dose, status, message):
        try:
            log_dose(self.store, self.identity.id, dose.medication_id, dose.key, status)
        except (ValueError, LookupError, PermissionError) as error:
            message.configure(text=str(error), text_color=RED)
            return
        except StoreUnavailable:
            message.configure(text="Could not save. The database is unavailable.", text_color=RED)
            return
        self.snoozed.pop(dose.key, None)
        self.refresh()

    def dose_row(self, parent, row, dose, message, show_status):
        text = f"{dose.time}   {dose.name}  ({dose.dosage})"
        if dose.instructions:
            text += f"\n        {dose.instructions}"
        ctk.CTkLabel(parent, text=text, anchor="w", justify="left").grid(
            row=row, column=0, sticky="w", padx=8, pady=4)
        if show_status:
            label, color = LABELS[dose.status]
            ctk.CTkLabel(parent, text=label, text_color=color, width=90, anchor="w").grid(
                row=row, column=1, sticky="w", padx=8)
        if dose.status != "upcoming":
            for col, (status, text, color) in enumerate((("taken", "Taken", GREEN),
                                                         ("skipped", "Skip", RED)), start=2):
                if dose.status == status:
                    continue  # already logged like this; the other button changes it
                ctk.CTkButton(parent, text=text, width=70, fg_color=color,
                              command=lambda s=status: self.log(dose, s, message)).grid(
                    row=row, column=col, padx=4)

    # ---- 'Reminders' page ----

    def build_page(self):
        ctk.CTkLabel(self.page, text="Today's doses. A reminder pops up when a dose is due.",
                     text_color=MUTED).pack()
        self.page_message = ctk.CTkLabel(self.page, text="")
        self.page_message.pack()
        self.table = ctk.CTkScrollableFrame(self.page)
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        self.table.grid_columnconfigure(0, weight=1)

    def fill_page(self, doses):
        for child in self.table.winfo_children():
            child.destroy()
        if doses is None:
            text = "Database unavailable."
        elif not doses:
            text = "No doses today. Add medicines with times in My Medicines."
        else:
            for row, dose in enumerate(doses):
                self.dose_row(self.table, row, dose, self.page_message, show_status=True)
            return
        ctk.CTkLabel(self.table, text=text, text_color=MUTED).grid(row=0, column=0, sticky="w", padx=8)

    # ---- pop-up ----

    def popup_open(self):
        return self.popup is not None and self.popup.winfo_exists()

    def show_popup(self, doses):
        if not self.popup_open():
            self.popup = ctk.CTkToplevel(self.app)
            self.popup.title("MediCare - Time for your medicine")
            self.popup.resizable(False, False)
            self.popup.protocol("WM_DELETE_WINDOW", self.snooze)
            self.popup.attributes("-topmost", True)
            self.app.bell()
        else:
            for child in self.popup.winfo_children():
                child.destroy()
        self.popup_doses = doses
        ctk.CTkLabel(self.popup, text="Time for your medicine", font=("Arial", 20, "bold")).pack(
            padx=20, pady=(16, 8))
        rows = ctk.CTkFrame(self.popup, fg_color="transparent")
        rows.pack(fill="x", padx=12)
        message = ctk.CTkLabel(self.popup, text="")
        for row, dose in enumerate(doses):
            self.dose_row(rows, row, dose, message, show_status=False)
        message.pack()
        ctk.CTkButton(self.popup, text=f"Remind me in {SNOOZE_MINUTES} minutes", fg_color="gray40",
                      command=self.snooze).pack(pady=(4, 16))
        self.popup.lift()
        self.popup.focus_force()

    def snooze(self):
        until = datetime.now() + timedelta(minutes=SNOOZE_MINUTES)
        for dose in self.popup_doses:
            self.snoozed[dose.key] = until
        self.popup.destroy()


def build_reminders_page(app, page, store, identity):
    """Fill the patient's 'Reminders' page and start checking for due doses."""
    return Reminders(app, page, store, identity)
