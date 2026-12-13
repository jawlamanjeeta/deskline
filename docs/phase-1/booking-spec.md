# Deskline booking spec

This spec uses a fictional barbershop as a test scenario for Deskline's appointment workflow. In this scenario, a caller asks for a haircut, chooses an available time, and confirms the appointment by voice. The demo uses a browser microphone and one dedicated Google Calendar test calendar.

## Business rules

| Setting | Demo rule |
|---|---|
| Service | One 30-minute haircut per appointment |
| Opening hours | Monday through Saturday, 10:00 a.m. to 6:00 p.m. Closed Sunday. |
| Slot starts | On the hour or half hour. The last start is 5:30 p.m. |
| Time zone and language | `Asia/Kolkata` (India Standard Time). Conversations are in English. Say the time zone when confirming the appointment. |
| Caller details | Collect a first name for the reservation. The confirmation is spoken. |
| Availability | A slot must start in the future, fit entirely within business hours, and have no overlap with a busy calendar block. A block ending when the slot starts is allowed. |
| Calendar entry | Use `Haircut - <first name>` as the title. Save the confirmed start and end with the correct time zone on the test calendar. |

## Booking flow

1. Ask for the preferred day and time. Resolve relative dates against the shop's local date. Ask a follow-up when the date or time is unclear. If the caller asks for options, offer up to two available slots.
2. Check the requested slot against the calendar. If it is busy or outside opening hours, explain briefly and offer available alternatives. If the availability check fails, say that availability cannot be verified and offer to retry.
3. Collect the first name and read back the reservation details, including the service, full date, time, and time zone. Ask whether to book that slot. If the caller changes the date, time, or name, read back the updated details and ask again. Recheck availability if the slot changes.
4. After a clear yes, recheck the slot immediately before creating the event. If the slot has been taken, offer another time and get a new confirmation. If the caller declines, end without creating an event.
5. Confirm the appointment aloud once Calendar returns or you verify the matching event. Use the same booking ID when retrying the same confirmed reservation. If the outcome is unclear, look up the event by that ID before confirming or retrying. If verification still fails, tell the caller the booking is unconfirmed.

## Acceptance criteria

- An agreed slot creates exactly one matching event. The event date, time, duration, and first name match the spoken confirmation.
- An ambiguous request, a declined booking, or an unavailable slot creates zero events for that request.
- A correction before confirmation replaces the earlier details. A retry of the same confirmed reservation leaves one event.
- The caller hears a success message only after Deskline can verify the event.

Use the [conversation scenarios](conversation-scenarios.md) to validate these rules.
