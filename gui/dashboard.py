"""Role-based dashboard with a sidebar. Opened by gui/login.py after sign-in."""
import customtkinter as ctk

from modules.authorization import can_view_setup, view_setup
from modules.dashboard_reports import get_dashboard_summary
from gui.appointments import build_appointments_page
from gui.medicines import build_medicines_page
from gui.reminders import build_reminders_page
from gui.renewal import build_doctor_requests_page, build_patient_renewal_page

# the buttons each role can see
SIDEBAR_ITEMS = {
    "patient": ["Dashboard", "My Medicines", "Appointments", "Reminders",
                "Medical Records", "Prescription Renewal", "Settings", "Logout"],
    "doctor": ["Dashboard", "My Patients", "Appointments",
               "Prescription Requests", "Patient Records", "Reports",
               "Settings", "Logout"],
    "admin": ["Dashboard", "Users & Roles", "Reports", "Settings", "Logout"],
}


def show_dashboard(app, identity, on_logout):
    """Fill the app window with the dashboard for the signed-in user.

    identity comes from Auth.sign_in (role is "Patient", "Doctor" or "Admin").
    on_logout is called when the Logout button is pressed.
    """
    role = identity.role.lower()
    names = SIDEBAR_ITEMS[role]

    for child in app.winfo_children():
        child.destroy()
    app.title("MediCare - " + identity.role)

    sidebar = ctk.CTkFrame(app, width=200)
    sidebar.pack(side="left", fill="y")
    ctk.CTkLabel(sidebar, text=identity.email, wraplength=180).pack(pady=(15, 10), padx=10)

    main_area = ctk.CTkFrame(app)
    main_area.pack(side="right", fill="both", expand=True)

    pages = {}
    for name in names:
        if name == "Logout":
            continue
        page = ctk.CTkFrame(main_area, fg_color="transparent")
        pages[name] = page
        ctk.CTkLabel(page, text=name, font=("Arial", 28, "bold")).pack(pady=20)

        if name == "Dashboard":
            cards_row = ctk.CTkFrame(page, fg_color="transparent")
            cards_row.pack(pady=10)
            summary = get_dashboard_summary(identity.id, role)
            cards = {
                "Today's Doses": summary["doses_today"],
                "Upcoming Appointments": summary["appointments"],
                "Pending Renewals": summary["renewals"],
            }
            for card_name, card_value in cards.items():
                card = ctk.CTkFrame(cards_row, width=190, height=110)
                card.pack(side="left", padx=10)
                card.pack_propagate(False)
                ctk.CTkLabel(card, text=card_name).pack(pady=(15, 5))
                ctk.CTkLabel(card, text=str(card_value), font=("Arial", 26, "bold")).pack()
        elif name == "My Medicines":
            build_medicines_page(page, app.auth.store, identity)
        elif name == "Appointments":
            build_appointments_page(page, app.auth.store, identity)
        elif name == "Reminders":
            build_reminders_page(app, page, app.auth.store, identity)
        elif name == "Prescription Renewal":
            build_patient_renewal_page(page, app.auth.store, identity)
        elif name == "Prescription Requests":
            build_doctor_requests_page(page, app.auth.store, identity)
        elif name == "Users & Roles" and can_view_setup(identity):
            message = ctk.CTkLabel(page, text="")
            ctk.CTkButton(page, text="View demo setup",
                          command=lambda m=message: m.configure(text=view_setup(app.auth))).pack(pady=5)
            message.pack()
        else:
            ctk.CTkLabel(page, text="No data yet").pack()

    def show_page(page_name):
        for p in pages.values():
            p.pack_forget()
        pages[page_name].pack(fill="both", expand=True)

    for name in names:
        command = on_logout if name == "Logout" else (lambda n=name: show_page(n))
        ctk.CTkButton(sidebar, text=name, command=command).pack(pady=5, padx=10)

    show_page("Dashboard")
