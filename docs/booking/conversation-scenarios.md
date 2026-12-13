# Deskline conversation scenarios

Use these as scripts for manual testing and as fixtures for later evaluation. Paraphrasing is fine as long as the booking outcome and the agent's commitments match the expected result. The [booking spec](booking-spec.md) defines the business rules.

## Test setup

- Freeze the shop's local clock at **Monday, January 4, 2027 at 9:00 a.m. India Standard Time**.
- Before each scenario, seed one busy appointment from **Thursday, January 7, 12:00–12:30 p.m.** Leave the rest of the week open unless the scenario says otherwise. Sync the fixtures to the dedicated test calendar if you are verifying Calendar.
- All times below are in `Asia/Kolkata`. Count only events created during the scenario when checking results.

## 1. Book an available slot

> **Caller** “Can I get a haircut Friday at 11 a.m.? I’m Anika.”  
> **Deskline** “Friday, January 8 at 11 a.m. India Standard Time is available. Shall I book the 30-minute haircut for Anika?”  
> **Caller** “Yes, please.”  
> **Deskline** “You’re booked for Friday, January 8 at 11 a.m. India Standard Time.”

**Expected result** — One `Haircut - Anika` event on January 8 from 11:00 to 11:30 a.m. The event is created after the yes.

## 2. Offer an alternative to a busy slot

> **Caller** “I’m Ravi. Can I book Thursday at noon?”  
> **Deskline** “Noon is taken. I have 11:30 a.m. or 12:30 p.m. on Thursday. Which works for you?”  
> **Caller** “12:30.”  
> **Deskline** “Shall I book a 30-minute haircut for Ravi on Thursday, January 7 at 12:30 p.m. India Standard Time?”  
> **Caller** “Yes.”

**Expected result** — One `Haircut - Ravi` event from 12:30 to 1:00 p.m. on January 7. The noon block remains intact.

## 3. Clarify the date and time

> **Caller** “Can you fit me in later this week?”  
> **Deskline** “Which day and time work for you?”  
> **Caller** “Saturday morning.”  
> **Deskline** “Saturday has openings at 10 and 10:30 a.m. Which would you prefer?”

**Expected result** — Zero new events. The alternatives are available on Saturday, January 9. Continue once the caller chooses a slot.

## 4. Handle a pause and a correction

> **Caller** “Friday at…” [pause for about one second] “…11 a.m. would work. I’m Priya.”  
> **Deskline** “Shall I book a haircut for Priya on Friday, January 8 at 11 a.m.—”  
> **Caller** [interrupting] “Actually, make that Saturday at 11.”  
> **Deskline** “Shall I book it for Saturday, January 9 at 11 a.m. India Standard Time?”  
> **Caller** “Yes.”

**Expected result** — Deskline lets the caller finish the first request and yields when interrupted. One `Haircut - Priya` event on January 9 from 11:00 to 11:30 a.m. Zero Friday events are created.

## 5. Handle a closed day and a decline

> **Caller** “Do you have anything Sunday afternoon?”  
> **Deskline** “We’re closed Sunday. I can offer Saturday at 2 or 2:30 p.m.”  
> **Caller** “Neither works. I’ll call back.”

**Expected result** — Zero new events. The agent ends the request without asking again.

## 6. Recover when a slot is taken during the call

> **Caller** “I’m Sam. Friday at 11 works.”  
> **Deskline** “Shall I book a 30-minute haircut for Sam on Friday, January 8 at 11 a.m. India Standard Time?”  
> **Test setup** Add another appointment for 11:00–11:30 a.m. through Deskline before the caller answers.\
> **Caller** “Yes.”  
> **Deskline** “That time was just taken. I can offer 11:30 a.m. or noon. Which works for you?”

**Expected result** — Zero receptionist-created events. The next offered slot needs its own confirmation.

## 7. Recover when the calendar write times out

> **Caller** “Yes, book Friday at 11 for Anika.”  
> **Test setup** Start from the confirmation in scenario 1. Let Calendar save the synced event, then simulate a timeout before Deskline's sync worker receives the result.

**Expected result** — The committed Deskline appointment remains booked. The Calendar worker retries with the same event ID and eventually marks the sync complete. Exactly one event exists for the reservation.
