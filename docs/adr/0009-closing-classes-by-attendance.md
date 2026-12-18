# 0009. Closing classes depending on whether attendance was taken

**Status:** accepted

## Context

After a class ends, its confirmed bookings must become `attended` or `no_show`. No-shows matter:
three in 30 days block a client from booking for 7 days (configurable per studio). But coaches do
not always take attendance. Marking every unmarked booking as a no-show would block innocent
clients the day a coach forgets.

## Options

1. **Unmarked → no-show.** Strict; punishes clients for a coach's omission.
2. **Unmarked → attended.** Lenient; makes no-show penalties impossible to enforce.
3. **Depend on whether the coach took attendance for that class**: if they saved attendance for
   anyone, unmarked bookings are no-shows; if attendance was never taken, they are attended.

## Decision

Option 3 (`unmarked_outcome` in `backend/app/modules/attendance/domain.py`, rule 13). Saving
attendance sets `class_sessions.attendance_taken`.

The `close-sessions` sweep runs `session_close_after_minutes` (default 120) after the end of each
class. For each class it:

- settles every confirmed booking with the rule above, applying the no-show policy (and the
  block, if the threshold is reached) only when attendance was taken;
- expires any open waitlist offer;
- marks the session `completed`.

Rows are locked with `SKIP LOCKED`, so overlapping runs are safe.

## Consequences

- Penalties apply only on evidence the coach provided; a forgotten roll call costs nothing.
- Coaches can still correct attendance until the class is closed; every change is audited.
- Covered by the attendance integration tests and by the E2E test in which a coach marks a client
  as attended.
