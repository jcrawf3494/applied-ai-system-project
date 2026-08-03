# PawPal+ — Staff Scheduling for a Pet-Care Business

## Original Project

This project builds on **PawPal+**, my project from Modules 1–3. The original
PawPal+ was a Streamlit app that helped a single pet owner plan care tasks
(walks, feedings, meds, grooming) for their pets: the owner entered tasks with
a priority, and a greedy scheduler assigned start times, detected overlapping
tasks, flagged feedings that mentioned a pet's listed allergens, and explained
why each task landed in its slot. It modeled the domain with `Owner`, `Pet`,
`Activity`, and `Scheduler` classes designed first in UML, then implemented in
Python with a pytest suite covering sorting, recurrence, and conflict
detection.

## Title and Summary

**PawPal+ (Staffed Edition)** turns the single-owner planner into the front
desk of a small pet-care business. Owners (or a staff member doing intake on
their behalf) fill out a request form describing what a pet needs — and
optionally which staffer they'd like. A staffing engine then builds the day's
schedule across a roster of **10 employees**, matching every task to someone
who is *qualified* for it (skills), *on shift* (weekly availability, including
split shifts), and *free* (no double-bookings), while honoring owner
preferences whenever possible and explaining every decision in plain English.

It matters because this is the real shape of the problem: a business doesn't
just order one person's day, it juggles many pets, many humans, uneven skill
coverage, and owners who ask for "the person Biscuit likes." The system does
the tedious matching and surfaces the judgment calls — unstaffable tasks,
missed preferences, allergy risks — to a human instead of guessing.

## Architecture Overview

The full diagram is in [`diagrams/system_diagram.mmd`](diagrams/system_diagram.mmd)
(Mermaid source). In short:

- **Input** — the Front desk intake form (owner mode or staff mode; staff mode
  shows live "who's open when" suggestions while typing). A demo fixture
  (`demo_data.py`) can load 10 employees and 20 pets with deliberately
  conflicting requests in one click.
- **Domain model** (`pawpal_system.py`) — `Owner`/`Pet` records, an `Employee`
  roster (weekly shift windows, skills, bookings), and pending `Activity`
  tasks for the working date.
- **Staffing engine** (`Scheduler.build_staffed_schedule`) — sorts tasks by
  priority, filters staff by skill, tries the owner's preferred staffer first,
  otherwise picks the qualified person with the earliest opening (ties go to
  the lightest workload). The pet's own bookings block every candidate, so a
  pet is never in two places at once. Anything unstaffable is returned
  **unassigned with an explanation** rather than silently dropped.
- **Safety checks** — duration-aware conflict detection (same pet or same
  staffer overlapping) and allergen scanning of feeding descriptions.
- **Output** — the Day board (chronological run sheet + per-staffer view),
  a "why each task landed where it did" panel, and warnings.
- **Humans in the loop** — the front desk reviews warnings, resolves
  unstaffed tasks, and can move times manually; the owner confirms the plan.
- **Testing** — two pytest suites verify the engine's promises (see below).

## Setup Instructions

1. **Requirements:** Python 3.10+.
2. **Create and activate a virtual environment** (from the project folder):

   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Run the app:**

   ```bash
   streamlit run app.py
   ```

5. **Try it fast:** in the sidebar, click **"Load the demo day"** (10 staffers,
   20 pets, ~40 conflicting requests), then on the **Front desk** page click
   **"Run the matcher."** Explore the **Day board**, **Staff**, and
   **Pets & owners** pages.

6. **Run the tests:**

   ```bash
   python -m pytest tests/ -v
   ```

## Sample Interactions

Outputs below are abridged to the relevant lines.

### 1. Three owners want the same walker at the same time

**Input (intake requests):** Biscuit — walk 08:00, priority 1, prefers
Marisol Vega. Luna — walk 08:00, priority 1, prefers Marisol Vega. Mochi —
walk 08:00, priority 2, prefers Marisol Vega.

**Output (schedule + reasoning):**

```
08:00–08:30  Biscuit  Morning neighborhood walk   Marisol Vega
08:30–09:00  Luna     Solo walk, quiet route      Marisol Vega
09:00–09:30  Mochi    Loop around the park        Marisol Vega

- 08:00 · Biscuit → Marisol Vega. Marisol Vega was requested by the owner
  and is free at 08:00.
- 08:30 · Luna → Marisol Vega. Marisol Vega was requested by the owner;
  their next opening is 08:30 (asked for 08:00).
- 09:00 · Mochi → Marisol Vega. Marisol Vega was requested by the owner;
  their next opening is 09:00 (asked for 08:00).
```

The preference is kept for all three; the lower-priority requests slide to
Marisol's next openings instead of being handed to a stranger.

### 2. The owner asks for someone who doesn't do that job

**Input:** Ziggy — training at 09:30, priority 2, prefers Jordan Blake
(Jordan is a walker; he doesn't train).

**Output:**

```
09:30–10:15  Ziggy  Agility drills  Nia Thompson

Owner preferences we couldn't honor:
- Ziggy — Agility drills: Jordan Blake was requested but doesn't handle
  training tasks — Nia Thompson handles training and can start at 09:30.
```

The system falls back to a qualified trainer and says exactly why, so the
front desk can relay it to the owner.

### 3. Allergy trap caught at scheduling time

**Input:** Biscuit (listed allergy: chicken) — feeding "Chicken & rice bowl"
at 12:00.

**Output:**

```
⚠️ Allergy risk on 2026-08-03: feeding 'Chicken & rice bowl' for Biscuit
mentions listed allergen 'chicken'.
```

The task still gets scheduled (the kitchen may just swap the protein), but a
human sees the warning before anyone opens a can.

### 4. Staff-mode intake suggests times and people

**Input:** a staff member doing intake picks *grooming* after 09:00 on a
Monday. (Sam Okafor, the main groomer, works Tue–Sat.)

**Output (live hint under the form):**

```
Openings for grooming after 09:00: Priya Nair at 09:00
```

If nobody qualified has an opening, the form warns before the request is even
added.

## Design Decisions

- **Assignment is explainable, not just optimal.** Every `StaffedEntry`
  carries a written reason. A scheduling tool a business trusts must answer
  "why did Rex get moved to 10:30?" — so explanations are produced *at
  decision time*, not reconstructed afterwards.
- **Preferences are honored by waiting, not swapping.** If the requested
  staffer is qualified, the engine books their next opening that day rather
  than silently substituting someone else at the exact requested minute. The
  trade-off (a later time in exchange for the right person) matches what pet
  owners actually want; the miss cases are reported.
- **Greedy priority-first matching instead of global optimization.** A true
  optimal assignment is a constraint-solving problem; greedy
  highest-priority-first is simple, fast, deterministic, and easy to explain.
  The trade-off is occasional non-optimal packing — accepted, because
  unstaffed tasks are flagged for a human instead of hidden.
- **Unstaffable work fails loudly.** If no qualified staffer has an opening,
  the task comes back unassigned with a reason. The system never invents
  capacity.
- **Weekly shift patterns with split shifts.** `Employee.shifts` maps weekday
  → list of windows, so a medication tech can work 06:30–10:00 *and*
  16:00–20:00 — needed for realistic cases like twice-daily insulin.
- **Re-running the matcher rebuilds the whole day.** Idempotent re-planning
  (clear the date's bookings, place everything again) avoids duplicate
  bookings at the cost of overwriting manual time tweaks; the UI warns about
  this.
- **The old single-caretaker path was kept** (`Caretaker`,
  `assign_caretakers`) so the Module 2/3 behavior and its tests still pass —
  the new engine is an addition, not a rewrite.

## Testing Summary

Two suites, run with `python -m pytest tests/ -v`:

- **`tests/test_pawpal.py`** (original 19 tests) — sorting correctness,
  recurrence on completion (daily/weekly, month/year rollovers), and
  duration-aware conflict detection, each with happy-path and edge cases.
- **`tests/test_staffing.py`** (new, 14 tests) — availability (shift starts,
  off days, tasks that can't fit), skill filtering, preference honoring and
  explained fallbacks, no staff/pet double-booking, idempotent re-runs, and
  intake suggestions.

**What worked:** designing the engine around one primitive —
`Employee.next_free_slot(date, duration, after, extra_busy)` — kept every
feature (preferences, fallbacks, pet-blocking, suggestions) a thin layer over
the same slot search, which made the behavior easy to test and reason about.

**What didn't (at first):** the original `detect_conflicts` flagged *any* two
overlapping tasks, which is wrong for a business — two different pets with two
different staffers at 10:00 is a normal Tuesday. It had to learn about
resources: only same-pet, same-staffer, or two-still-unassigned overlaps are
real conflicts. Streamlit's session state also bites on hot-reload (cached
objects missing new fields), which is why the app versions its state and
rebuilds when the backend changes shape.

**What I learned:** the hard part of scheduling isn't placing tasks — it's
deciding what happens when you *can't*, and saying so clearly. Getting the
constraint order right (skill → preference → availability → workload) and
failing loudly on the leftovers made the system feel trustworthy in a way the
pure optimizer never did.

## Demo Walkthrough

1. Launch the app and click **"Load the demo day"** in the sidebar.
2. On **Front desk**, click **"Run the matcher"** — the day is built, with
   the schedule table, unstaffable tasks, missed preferences, and allergy
   warnings shown below.
3. Open the **"Why each task landed where it did"** expander for per-task
   reasoning.
4. Visit the **Day board** for the chronological run sheet and the
   per-staffer view; mark tasks done or move them manually.
5. Switch the intake mode to **"Staff member"** on the Front desk, pick a
   task type and time, and watch the live availability hints update.
