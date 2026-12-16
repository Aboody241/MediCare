from modules.dashboard_reports import get_dashboard_summary
import customtkinter as ctk

# CHANGE THIS to "patient", "doctor" or "admin" to test each one
role = "patient"

# the buttons each role can see
sidebar_items = {
    "patient": ["Dashboard", "My Medicines", "Appointments", "Reminders",
                "Medical Records", "Prescription Renewal", "Settings", "Logout"],
    "doctor": ["Dashboard", "My Patients", "Appointments",
               "Prescription Requests", "Patient Records", "Reports",
               "Settings", "Logout"],
    "admin": ["Dashboard", "Users & Roles", "Reports", "Settings", "Logout"],
}

names = sidebar_items[role]

app = ctk.CTk()
app.title("MediCare - " + role)
app.geometry("900x500")

sidebar = ctk.CTkFrame(app, width=200)
sidebar.pack(side="left", fill="y")

main_area = ctk.CTkFrame(app)
main_area.pack(side="right", fill="both", expand=True)

pages = {}

for name in names:
    page = ctk.CTkFrame(main_area, fg_color="transparent")
    pages[name] = page

    ctk.CTkLabel(page, text=name, font=("Arial", 28, "bold")).pack(pady=20)

    if name == "Dashboard":
        cards_row = ctk.CTkFrame(page, fg_color="transparent")
        cards_row.pack(pady=10)

        summary = get_dashboard_summary(1, role)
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
    else:
        ctk.CTkLabel(page, text="No data yet").pack()

def show_page(page_name):
    for p in pages.values():
        p.pack_forget()
    pages[page_name].pack(fill="both", expand=True)

for name in names:
    ctk.CTkButton(sidebar, text=name,
                  command=lambda n=name: show_page(n)).pack(pady=5, padx=10)

show_page("Dashboard")

app.mainloop()