"""'Appointments' page (FR-04): patients book and cancel, doctors confirm, complete or cancel."""
from datetime import date, timedelta

import customtkinter as ctk

from modules.appointment import available_slots, book_appointment, change_status, get_appointments, get_doctors
from modules.user_store import StoreUnavailable

GREEN, RED, MUTED = "#00675F", "#96382E", "gray50"
NO_TIMES = "No free times"


def build_appointments_page(page, store, identity):
    """Fill an empty dashboard page frame for a patient or a doctor."""
    is_patient = identity.role == "Patient"
    message = ctk.CTkLabel(page, text="")

    if is_patient:
        # ---- book form: doctor, day, free time ----
        form = ctk.CTkFrame(page)
        form.pack(fill="x", padx=20, pady=(0, 10))
        doctors = {f"{d.name} ({d.specialty})": d for d in get_doctors(store)}
        days = {}
        for n in range(14):  # the next two weeks
            day = date.today() + timedelta(days=n)
            days[day.strftime("%a %d %b")] = day

        doctor_menu = ctk.CTkOptionMenu(form, values=list(doctors) or ["No doctors"], width=260,
                                        command=lambda _: show_free_times())
        day_menu = ctk.CTkOptionMenu(form, values=list(days), width=130, command=lambda _: show_free_times())
        time_menu = ctk.CTkOptionMenu(form, values=[NO_TIMES], width=120)
        doctor_menu.pack(side="left", padx=10, pady=10)
        day_menu.pack(side="left", padx=10)
        time_menu.pack(side="left", padx=10)

        def show_free_times():
            doctor = doctors.get(doctor_menu.get())
            times = available_slots(store, doctor.id, days[day_menu.get()]) if doctor else []
            time_menu.configure(values=times or [NO_TIMES])
            time_menu.set(times[0] if times else NO_TIMES)

        def book():
            doctor = doctors.get(doctor_menu.get())
            if not doctor or time_menu.get() == NO_TIMES:
                message.configure(text="Pick a doctor and a day with free times.", text_color=RED)
                return
            try:
                book_appointment(store, identity.id, doctor.id, days[day_menu.get()], time_menu.get())
                message.configure(text="Booked. The doctor will confirm it.", text_color=GREEN)
            except ValueError as error:  # includes "that time was just booked"
                message.configure(text=str(error), text_color=RED)
            except StoreUnavailable:
                message.configure(text="Could not book. The database is unavailable.", text_color=RED)
            show_free_times()
            show_list()

        ctk.CTkButton(form, text="Book", width=90, command=book).pack(side="left", padx=10)
        show_free_times()

    message.pack()

    # ---- the list ----
    table = ctk.CTkScrollableFrame(page)
    table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def set_status(appointment_id, status):
        try:
            change_status(store, identity, appointment_id, status)
            message.configure(text=f"Appointment {status}.", text_color=GREEN)
        except (ValueError, LookupError) as error:
            message.configure(text=str(error), text_color=RED)
        if is_patient:
            show_free_times()
        show_list()

    def show_list():
        for child in table.winfo_children():
            child.destroy()
        appointments = get_appointments(store, identity)
        if not appointments:
            ctk.CTkLabel(table, text="No appointments yet.", text_color=MUTED).grid(row=0, column=0)
        for row, a in enumerate(appointments):
            ctk.CTkLabel(table, text=a.date_time, width=140, anchor="w").grid(row=row, column=0, padx=6, pady=3)
            ctk.CTkLabel(table, text=a.with_name, width=200, anchor="w").grid(row=row, column=1, padx=6)
            ctk.CTkLabel(table, text=a.status.capitalize(), width=90, anchor="w").grid(row=row, column=2, padx=6)
            if a.status in ("completed", "cancelled"):
                continue
            buttons = []
            if not is_patient and a.status == "pending":
                buttons.append(("Confirm", "confirmed"))
            if not is_patient:
                buttons.append(("Done", "completed"))
            buttons.append(("Cancel", "cancelled"))
            for col, (text, status) in enumerate(buttons, start=3):
                ctk.CTkButton(table, text=text, width=80,
                              command=lambda i=a.id, s=status: set_status(i, s)).grid(row=row, column=col, padx=4)

    show_list()
