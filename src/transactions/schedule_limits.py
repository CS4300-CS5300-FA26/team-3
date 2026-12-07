"""Bound the reminder email one student can cause on the shared account."""
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import F

from transactions.models import Transaction


# The daily check also uses this as its email limit per student and run, so it
# never holds back reminders for a student within the schedule limit.
MAX_SCHEDULES_PER_STUDENT = 25
SCHEDULE_LIMIT_ERROR = (
    f"You can have up to {MAX_SCHEDULES_PER_STUDENT} repeating expenses. "
    "Delete one or stop it from repeating first."
)


def can_save_schedule(entry):
    """Return whether saving this entry keeps its owner within the limit.

    Call this inside the transaction that saves the entry. Locking the student
    makes simultaneous saves take turns, so they cannot share the last place.
    """
    if entry.recurrence == Transaction.Recurrence.NONE:
        return True
    student = get_user_model().objects.filter(pk=entry.owner_id)
    if connection.vendor == "sqlite":
        # SQLite has no row locks, so take its write lock before counting.
        student.update(is_active=F("is_active"))
    # no_key lets other requests save rows that reference this student.
    student.select_for_update(no_key=True).get()

    schedules = Transaction.objects.filter(
        owner_id=entry.owner_id, is_demo=False,
    ).exclude(recurrence=Transaction.Recurrence.NONE)
    # Read the saved row, not the form's copy, which may be out of date. An
    # existing schedule stays editable even if the student is over the limit.
    if entry.pk and schedules.filter(pk=entry.pk).exists():
        return True
    return schedules.count() < MAX_SCHEDULES_PER_STUDENT
