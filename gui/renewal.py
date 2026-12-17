"""Prescription renewal pages (FR-05).
Patient: "Prescription Renewal" lists their prescriptions and sends renewal requests.
Doctor: "Prescription Requests" lists pending requests to approve or reject."""
import customtkinter as ctk

from modules.renewal import get_pending_requests, get_prescriptions, request_renewal, review_renewal
from modules.user_store import StoreUnavailable

GREEN, RED, MUTED = "#00675F", "#96382E", "gray50"


def build_patient_renewal_page(page, store, identity):
    message = ctk.CTkLabel(page, text="")
    message.pack()
    table = ctk.CTkScrollableFrame(page)
    table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def ask(prescription_id):
        try:
            request_renewal(store, identity, prescription_id)
            message.configure(text="Request sent. Your doctor will review it.", text_color=GREEN)
        except (ValueError, LookupError) as error:
            message.configure(text=str(error), text_color=RED)
        except StoreUnavailable:
            message.configure(text="Could not send. The database is unavailable.", text_color=RED)
        show_list()

    def show_list():
        for child in table.winfo_children():
            child.destroy()
        prescriptions = get_prescriptions(store, identity)
        if not prescriptions:
            ctk.CTkLabel(table, text="No prescriptions yet.", text_color=MUTED).grid(row=0, column=0)
        for row, p in enumerate(prescriptions):
            status = p.request.capitalize() or "-"
            if p.request == "rejected" and p.reason:
                status += f": {p.reason}"
            ctk.CTkLabel(table, text=p.details, width=260, anchor="w").grid(row=row, column=0, padx=6, pady=3)
            ctk.CTkLabel(table, text=p.doctor, width=140, anchor="w").grid(row=row, column=1, padx=6)
            ctk.CTkLabel(table, text=p.date, width=90, anchor="w").grid(row=row, column=2, padx=6)
            ctk.CTkLabel(table, text=status, width=160, anchor="w").grid(row=row, column=3, padx=6)
            if p.request != "pending":
                ctk.CTkButton(table, text="Request renewal", width=120,
                              command=lambda i=p.id: ask(i)).grid(row=row, column=4, padx=4)

    show_list()


def build_doctor_requests_page(page, store, identity):
    message = ctk.CTkLabel(page, text="")
    message.pack()
    table = ctk.CTkScrollableFrame(page)
    table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def answer(request_id, approved, reason_box=None):
        reason = reason_box.get() if reason_box else ""
        try:
            review_renewal(store, identity, request_id, approved, reason)
            message.configure(text="Request approved." if approved else "Request rejected.", text_color=GREEN)
        except (ValueError, LookupError) as error:
            message.configure(text=str(error), text_color=RED)
        show_list()

    def show_list():
        for child in table.winfo_children():
            child.destroy()
        requests = get_pending_requests(store, identity)
        if not requests:
            ctk.CTkLabel(table, text="No requests waiting.", text_color=MUTED).grid(row=0, column=0)
        for row, r in enumerate(requests):
            ctk.CTkLabel(table, text=r.patient, width=160, anchor="w").grid(row=row, column=0, padx=6, pady=3)
            ctk.CTkLabel(table, text=r.details, width=240, anchor="w").grid(row=row, column=1, padx=6)
            reason = ctk.CTkEntry(table, placeholder_text="Reason (if rejecting)", width=170)
            reason.grid(row=row, column=2, padx=6)
            ctk.CTkButton(table, text="Approve", width=80,
                          command=lambda i=r.id: answer(i, True)).grid(row=row, column=3, padx=4)
            ctk.CTkButton(table, text="Reject", width=80, fg_color=RED,
                          command=lambda i=r.id, box=reason: answer(i, False, box)).grid(row=row, column=4, padx=4)

    show_list()
