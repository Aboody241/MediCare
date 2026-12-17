# Dashboard and reports module
# Works out the numbers shown on the dashboard cards, for each role.
from datetime import datetime

from modules.appointment import get_appointments
from modules.reminders import todays_doses
from modules.renewal import get_pending_requests, get_prescriptions


def upcoming(appointments, now):
    """Appointments still to come that are not cancelled or completed."""
    return [a for a in appointments
            if a.status in ("pending", "confirmed") and a.date_time >= now.strftime("%Y-%m-%d %H:%M")]


def get_dashboard_summary(store, identity, now=None):
    """{card title: number} for the signed-in user's dashboard."""
    now = now or datetime.now()
    if identity.role == "Patient":
        return {
            "Today's Doses": len(todays_doses(store, identity.id, now)),
            "Upcoming Appointments": len(upcoming(get_appointments(store, identity), now)),
            "Pending Renewals": len([p for p in get_prescriptions(store, identity) if p.request == "pending"]),
        }
    if identity.role == "Doctor":
        coming = upcoming(get_appointments(store, identity), now)
        today = now.date().isoformat()
        return {
            "Today's Appointments": len([a for a in coming if a.date_time.startswith(today)]),
            "Upcoming Appointments": len(coming),
            "Renewal Requests": len(get_pending_requests(store, identity)),
        }
    return {  # Admin
        "Patients": store.count_users("patient"),
        "Doctors": store.count_users("doctor"),
        "All Users": store.count_users(),
    }
