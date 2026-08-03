"""PawPal+ core domain model and scheduling logic.

This module defines the data classes (Activity, Pet, Owner, Schedule,
Caretaker, Scheduler, PlanEntry) that power the PawPal+ pet-care planner, plus
the algorithms the Streamlit app in app.py drives.

Features added on top of the starter classes
---------------------------------------------
- Task completion + auto-recurrence: marking a 'daily'/'weekly' task complete
  spawns the next occurrence (see Activity.create_next_occurrence and
  Scheduler.mark_task_complete).
- Change a task's time and sort a day by time (Activity.change_time,
  Scheduler.change_task_time, Scheduler.sort_tasks_by_time).
- Duration-aware conflict detection over time intervals
  (Scheduler.detect_conflicts) instead of exact-time matches.
- Priority-based day planning: Scheduler.build_plan greedily assigns times,
  Scheduler.find_next_free_slot finds gaps, and Scheduler.explain_schedule
  narrates the result.
- Preference/assignment helpers: Scheduler.check_allergy_conflicts flags unsafe
  feedings, Scheduler.assign_caretakers distributes tasks to caretakers.

Time is represented throughout as zero-padded 'HH:MM' strings; the module-level
helpers below convert to/from integer minutes so the scheduling math is simple.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple


def time_to_minutes(hhmm: str) -> int:
    """Convert an 'HH:MM' clock string into minutes since midnight (0–1439)."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def minutes_to_time(total_minutes: int) -> str:
    """Convert minutes since midnight back into a zero-padded 'HH:MM' string.

    Wraps around a 24-hour day so arithmetic that spills past midnight stays valid.
    """
    total_minutes %= 24 * 60
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


# Weekday keys used by Employee.shifts — index matches datetime.weekday().
WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# The service types the business offers. The UI builds its dropdowns from this
# list and Employee.skills is a subset of it.
TASK_TYPES = [
    "walk", "feeding", "medication", "grooming", "vet",
    "pickup", "enrichment", "training", "other",
]

# Default length in minutes for each task type, used when the intake form
# doesn't override the duration.
DEFAULT_DURATIONS = {
    "walk": 30,
    "feeding": 15,
    "medication": 10,
    "grooming": 60,
    "vet": 60,
    "pickup": 20,
    "enrichment": 25,
    "training": 45,
    "other": 30,
}


def weekday_key(date: str) -> str:
    """Return the 'mon'…'sun' key for a 'YYYY-MM-DD' date string."""
    return WEEKDAY_KEYS[datetime.strptime(date, "%Y-%m-%d").weekday()]


@dataclass
class Activity:
    """A single pet-care task (walk, feeding, vet visit, etc.).

    ``time`` is the start time as an 'HH:MM' string; combined with
    ``duration_minutes`` it defines the task's time interval, which the
    scheduler uses for conflict detection and planning. ``priority`` orders
    tasks when building a plan (1 = highest, 5 = lowest).
    """
    type: str
    description: str
    date: str
    time: str
    frequency: str = "one-time"
    duration_minutes: int = 30   # how long the task takes; used to build time intervals
    priority: int = 3            # 1 = highest priority, 5 = lowest; drives plan ordering
    status: str = "pending"
    is_complete: bool = False
    pet_name: str = ""
    caretaker_name: str = ""         # employee/caretaker the task is assigned to
    preferred_employee: str = ""     # staffer the owner asked for, if any

    def mark_complete(self) -> None:
        """Mark this activity as done and update its status string."""
        self.is_complete = True
        self.status = "complete"

    def change_time(self, new_time: str) -> None:
        """Update this activity's scheduled time. Expects an 'HH:MM' string."""
        self.time = new_time

    def start_minutes(self) -> int:
        """Return this activity's start time as minutes since midnight."""
        return time_to_minutes(self.time)

    def end_minutes(self) -> int:
        """Return this activity's end time (start + duration) as minutes since midnight."""
        return self.start_minutes() + self.duration_minutes

    def end_time(self) -> str:
        """Return the 'HH:MM' clock time this activity ends, based on its duration."""
        return minutes_to_time(self.end_minutes())

    def overlaps(self, other: "Activity") -> bool:
        """Return True if this activity's time interval overlaps another's.

        Uses the standard half-open interval test: two ranges [s, e) overlap
        when each starts before the other ends.
        """
        return self.start_minutes() < other.end_minutes() and other.start_minutes() < self.end_minutes()

    def is_recurring(self) -> bool:
        """Return True if this task repeats on a 'daily' or 'weekly' cadence."""
        return self.frequency in ("daily", "weekly")

    def create_next_occurrence(self) -> Optional["Activity"]:
        """Return a fresh, pending copy of this task for its next occurrence.

        Uses timedelta to advance the date accurately: +1 day for 'daily'
        tasks and +7 days for 'weekly' tasks. Returns None for one-time tasks,
        so callers can safely check the result before scheduling it.
        """
        if not self.is_recurring():
            return None

        delta = timedelta(days=1) if self.frequency == "daily" else timedelta(weeks=1)
        current_date = datetime.strptime(self.date, "%Y-%m-%d").date()
        next_date = current_date + delta

        return Activity(
            type=self.type,
            description=self.description,
            date=next_date.isoformat(),
            time=self.time,
            frequency=self.frequency,
            duration_minutes=self.duration_minutes,
            priority=self.priority,
            pet_name=self.pet_name,
            caretaker_name=self.caretaker_name,
        )


@dataclass
class Pet:
    name: str
    breed: str
    allergies: List[str] = field(default_factory=list)
    notes: str = ""
    activities: List[Activity] = field(default_factory=list)
    owner: Optional[Owner] = None

    def add_activity(self, activity: Activity) -> None:
        """Stamp the pet's name onto the activity and append it to the pet's list."""
        activity.pet_name = self.name
        self.activities.append(activity)

    def add_notes(self, note: str) -> None:
        """Append a new note to the pet's existing notes."""
        self.notes = f"{self.notes}\n{note}".strip()

    def update_info(self, **kwargs) -> None:
        """Update any pet attribute by passing it as a keyword argument."""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)


@dataclass
class Owner:
    name: str
    contact_info: str
    payment_info: str
    pets: List[Pet] = field(default_factory=list)

    def add_owner(self) -> None:
        """Print a confirmation that this owner has been registered."""
        print(f"Owner '{self.name}' registered | contact: {self.contact_info}")

    def link_owner_to_pet(self, pet: Pet) -> None:
        """Set this owner on the pet and add the pet to the owner's list."""
        pet.owner = self
        if pet not in self.pets:
            self.pets.append(pet)

    def add_additional_pet(self, pet: Pet) -> None:
        """Link an additional pet to this owner, avoiding duplicates."""
        pet.owner = self
        if pet not in self.pets:
            self.pets.append(pet)

    def contact_owner(self) -> None:
        """Print the owner's contact information."""
        print(f"Contacting {self.name} at {self.contact_info}")

    def take_payment(self) -> None:
        """Print a payment processing confirmation for this owner."""
        print(f"Processing payment for {self.name} via {self.payment_info}")

    def get_all_tasks(self) -> List[Activity]:
        """Return a flat list of every activity across all of this owner's pets."""
        tasks = []
        for pet in self.pets:
            tasks.extend(pet.activities)
        return tasks


@dataclass
class Schedule:
    date: str
    activities: List[Activity] = field(default_factory=list)

    def add_activity(self, activity: Activity) -> None:
        """Append an activity to this schedule's list."""
        self.activities.append(activity)

    def get_daily_schedule(self) -> List[Activity]:
        """Return all activities for this day sorted by time."""
        return sorted(self.activities, key=lambda a: a.time)

    def get_tasks_for_pet(self, pet: Pet) -> List[Activity]:
        """Return only the activities on this schedule that belong to the given pet."""
        return [a for a in self.activities if a.pet_name == pet.name]


@dataclass
class Caretaker:
    name: str
    contact_info: str
    availability: bool = True
    assigned_pets: List[Pet] = field(default_factory=list)
    schedules: List[Schedule] = field(default_factory=list)

    def add_assignment(self, pet: Pet) -> None:
        """Add a pet to this caretaker's assigned list, avoiding duplicates."""
        if pet not in self.assigned_pets:
            self.assigned_pets.append(pet)

    def add_schedule(self, schedule: Schedule) -> None:
        """Append a Schedule object to this caretaker's schedule list."""
        self.schedules.append(schedule)

    def modify_schedule(self, date: str, old_activity: Activity, new_activity: Activity) -> None:
        """Replace an existing activity on a given date with a new one."""
        for schedule in self.schedules:
            if schedule.date == date and old_activity in schedule.activities:
                idx = schedule.activities.index(old_activity)
                schedule.activities[idx] = new_activity
                return

    def contact(self) -> None:
        """Print this caretaker's contact information."""
        print(f"Contacting {self.name} at {self.contact_info}")

    def schedule_walk(self, pet: Pet, date: str, time: str) -> None:
        """Create a walk activity for the pet and add it to the correct day's schedule."""
        activity = Activity(
            type="walk",
            description=f"Walk for {pet.name}",
            date=date,
            time=time,
            pet_name=pet.name,
            caretaker_name=self.name,
        )
        pet.add_activity(activity)
        self._get_or_create_schedule(date).add_activity(activity)

    def schedule_pickup(self, pet: Pet, date: str, time: str) -> None:
        """Create a pickup activity for the pet and add it to the correct day's schedule."""
        activity = Activity(
            type="pickup",
            description=f"Pickup for {pet.name}",
            date=date,
            time=time,
            pet_name=pet.name,
            caretaker_name=self.name,
        )
        pet.add_activity(activity)
        self._get_or_create_schedule(date).add_activity(activity)

    def _get_or_create_schedule(self, date: str) -> Schedule:
        """Return the existing Schedule for a date, or create and store a new one."""
        for schedule in self.schedules:
            if schedule.date == date:
                return schedule
        new_schedule = Schedule(date=date)
        self.schedules.append(new_schedule)
        return new_schedule


@dataclass
class Employee:
    """A staff member with a weekly shift pattern, a skill set, and bookings.

    ``shifts`` maps weekday keys ('mon'…'sun') to a list of ('HH:MM', 'HH:MM')
    windows, so split shifts (e.g. a morning and an evening block) are
    supported. ``skills`` is the subset of TASK_TYPES this person handles.
    ``assignments`` holds the activities the staffing engine has booked them
    for; it is the source of truth for "is this person free at 10:15?".
    """
    name: str
    role: str = "Pet care specialist"
    contact_info: str = ""
    skills: List[str] = field(default_factory=lambda: list(TASK_TYPES))
    shifts: Dict[str, List[Tuple[str, str]]] = field(default_factory=dict)
    assignments: List[Activity] = field(default_factory=list)

    def can_do(self, task_type: str) -> bool:
        """Return True if this employee is qualified for the given task type."""
        return task_type in self.skills

    def shift_windows(self, date: str) -> List[Tuple[int, int]]:
        """Return this date's shift windows as sorted (start, end) minute pairs."""
        windows = self.shifts.get(weekday_key(date), [])
        return sorted(
            (time_to_minutes(start), time_to_minutes(end)) for start, end in windows
        )

    def shift_label(self, date: str) -> str:
        """Return a display string like '08:00–16:00' (or 'off') for a date."""
        windows = self.shifts.get(weekday_key(date), [])
        if not windows:
            return "off"
        return ", ".join(f"{start}–{end}" for start, end in windows)

    def is_working(self, date: str, start_min: int, duration: int) -> bool:
        """Return True if [start, start+duration) fits inside one shift window."""
        return any(
            ws <= start_min and start_min + duration <= we
            for ws, we in self.shift_windows(date)
        )

    def busy_intervals(self, date: str) -> List[Tuple[int, int]]:
        """Return (start, end) minute intervals already booked on a date."""
        return sorted(
            (a.start_minutes(), a.end_minutes())
            for a in self.assignments
            if a.date == date and not a.is_complete
        )

    def is_free(self, date: str, start_min: int, duration: int) -> bool:
        """Return True if on shift and unbooked for the whole interval."""
        if not self.is_working(date, start_min, duration):
            return False
        end = start_min + duration
        return all(
            not (busy_start < end and start_min < busy_end)
            for busy_start, busy_end in self.busy_intervals(date)
        )

    def next_free_slot(
        self,
        date: str,
        duration: int,
        after_min: int = 0,
        extra_busy: List[Tuple[int, int]] = (),
    ) -> Optional[int]:
        """Earliest minute ≥ after_min where a task of this length fits, else None.

        Walks each shift window in order, skipping past booked intervals (both
        the employee's own bookings and any caller-supplied ``extra_busy``
        blocks, e.g. times when the pet itself is already occupied).
        """
        busy = sorted(list(self.busy_intervals(date)) + [tuple(b) for b in extra_busy])
        for window_start, window_end in self.shift_windows(date):
            start = max(window_start, after_min)
            while start + duration <= window_end:
                clash = next(
                    (b for b in busy if b[0] < start + duration and start < b[1]),
                    None,
                )
                if clash is None:
                    return start
                start = clash[1]  # jump past the blocking interval and retry
        return None

    def minutes_assigned(self, date: str) -> int:
        """Total booked minutes on a date — used to balance workload."""
        return sum(
            a.duration_minutes for a in self.assignments if a.date == date
        )


@dataclass
class PlanEntry:
    """One placed task in a computed plan, with the reasoning behind its slot.

    Fields:
        activity: the task that was placed.
        scheduled_time: the 'HH:MM' start time the planner assigned it.
        original_time: the task's requested time before planning.
        was_moved: True if the planner had to shift it off its requested time.
        reason: a human-readable explanation of why it landed in this slot.
    """
    activity: Activity
    scheduled_time: str
    original_time: str
    was_moved: bool
    reason: str


@dataclass
class StaffedEntry:
    """One task placed by the staffing engine: who does it, when, and why.

    Fields:
        activity: the task that was matched.
        employee_name: staffer it was assigned to, or None if nobody could take it.
        scheduled_time: 'HH:MM' start the engine settled on (None if unassigned).
        original_time: the time the owner originally asked for.
        was_moved: True if the engine had to shift it off the requested time.
        preference_honored: True/False when the owner named a staffer,
            None when they had no preference.
        reason: a human-readable explanation of the decision.
    """
    activity: Activity
    employee_name: Optional[str]
    scheduled_time: Optional[str]
    original_time: str
    was_moved: bool
    preference_honored: Optional[bool]
    reason: str


@dataclass
class Scheduler:
    """Top-level coordinator: owns the owners/caretakers and runs the planning.

    Beyond simple lookups (by date/pet/status), this class provides the
    higher-level scheduling features: recurrence on completion, duration-aware
    conflict detection, priority-based planning with explanations, allergy
    checks, and caretaker assignment.
    """
    owners: List[Owner] = field(default_factory=list)
    caretakers: List[Caretaker] = field(default_factory=list)  # pool used by assign_caretakers
    employees: List[Employee] = field(default_factory=list)    # staff pool for the staffing engine

    def add_owner(self, owner: Owner) -> None:
        """Register an owner with the scheduler, avoiding duplicates."""
        if owner not in self.owners:
            self.owners.append(owner)

    def add_caretaker(self, caretaker: Caretaker) -> None:
        """Register a caretaker with the scheduler, avoiding duplicates."""
        if caretaker not in self.caretakers:
            self.caretakers.append(caretaker)

    def get_all_tasks(self) -> List[Activity]:
        """Return every activity across all owners and their pets."""
        tasks = []
        for owner in self.owners:
            tasks.extend(owner.get_all_tasks())
        return tasks

    def get_tasks_by_date(self, date: str) -> List[Activity]:
        """Return all activities scheduled on the given date."""
        return [t for t in self.get_all_tasks() if t.date == date]

    def get_tasks_by_pet(self, pet_name: str) -> List[Activity]:
        """Return all activities belonging to the pet with the given name."""
        return [t for t in self.get_all_tasks() if t.pet_name == pet_name]

    def get_incomplete_tasks(self) -> List[Activity]:
        """Return all activities that have not yet been marked complete."""
        return [t for t in self.get_all_tasks() if not t.is_complete]

    def mark_task_complete(self, activity: Activity) -> Optional[Activity]:
        """Mark a task complete and auto-schedule its next occurrence if recurring.

        For 'daily' and 'weekly' tasks, a new pending Activity is created for the
        next date and added to the same pet's activity list. Returns that new
        Activity, or None for one-time tasks.
        """
        activity.mark_complete()

        next_task = activity.create_next_occurrence()
        if next_task is not None:
            pet = self._find_pet(activity.pet_name)
            if pet is not None:
                pet.add_activity(next_task)
        return next_task

    def change_task_time(self, activity: Activity, new_time: str) -> None:
        """Change the scheduled time ('HH:MM') of a task via the scheduler."""
        activity.change_time(new_time)

    def add_task(self, pet: Pet, activity: Activity) -> None:
        """Add an activity directly to a pet via the scheduler."""
        pet.add_activity(activity)

    def sort_tasks_by_time(self, tasks: List[Activity]) -> List[Activity]:
        """Return the given tasks sorted chronologically by their 'HH:MM' time.

        Sorting the zero-padded 'HH:MM' strings directly (via a lambda key) is
        equivalent to sorting by clock time, so no datetime parsing is needed.
        """
        return sorted(tasks, key=lambda t: t.time)

    def get_daily_schedule(self, date: str) -> List[Activity]:
        """Return all activities for a given date sorted by time."""
        return self.sort_tasks_by_time(self.get_tasks_by_date(date))

    def detect_conflicts(self, date: str) -> List[str]:
        """Duration-aware conflict detection for a given date.

        Each task is treated as a time interval [start, start + duration). Tasks
        are sorted by start time and swept once; a warning is produced for every
        overlapping pair that actually competes for the same resource:

        - the same pet booked in two places at once,
        - the same staffer booked for two tasks at once, or
        - two still-unassigned tasks fighting for the same slot.

        Two tasks for different pets handled by different staffers may run in
        parallel — that's normal for a business with a team — so they are NOT
        flagged. Because the tasks are sorted, the inner scan stops as soon as
        a later task starts after the current one ends, keeping this close to
        O(n log n). Never raises: an empty list means no conflicts.
        """
        tasks = sorted(self.get_tasks_by_date(date), key=lambda t: t.start_minutes())

        warnings: List[str] = []
        for i, current in enumerate(tasks):
            for later in tasks[i + 1:]:
                if later.start_minutes() >= current.end_minutes():
                    break  # sorted by start, so nothing after this can overlap `current`
                same_pet = current.pet_name == later.pet_name
                same_staff = current.caretaker_name == later.caretaker_name
                if not (same_pet or same_staff):
                    continue  # different pets, different staffers → runs in parallel
                warnings.append(
                    f"⚠️ Conflict on {date}: "
                    f"{current.pet_name} — {current.description} "
                    f"({current.time}–{current.end_time()}) overlaps "
                    f"{later.pet_name} — {later.description} "
                    f"({later.time}–{later.end_time()})"
                )
        return warnings

    def find_next_free_slot(
        self, date: str, duration_minutes: int, after_time: str = "00:00"
    ) -> str:
        """Return the earliest 'HH:MM' on `date` where a task of the given length fits.

        Scans the existing tasks (as busy intervals, sorted by start) and returns
        the first start time at or after `after_time` where a `duration_minutes`
        block does not overlap anything already scheduled.
        """
        busy = sorted(
            (t.start_minutes(), t.end_minutes()) for t in self.get_tasks_by_date(date)
        )
        start = time_to_minutes(after_time)
        for busy_start, busy_end in busy:
            if start + duration_minutes <= busy_start:
                break  # the block fits in the gap before this busy interval
            if start < busy_end:
                start = busy_end  # pushed past the conflict
        return minutes_to_time(start)

    def build_plan(self, date: str, apply: bool = False) -> List[PlanEntry]:
        """Build a conflict-free plan for a date, greedily by priority.

        Tasks are considered highest-priority first (lower `priority` number wins,
        ties broken by requested time). Each task is placed at its requested time
        if free, otherwise pushed to the earliest later slot that avoids every
        task already placed. Returns PlanEntry objects (sorted by scheduled time)
        describing where each task landed and why.

        By default this is a non-destructive proposal (the activities keep their
        original times). Pass ``apply=True`` to commit the assigned times back
        onto each activity, turning the proposal into the day's real schedule.
        """
        candidates = sorted(
            self.get_tasks_by_date(date),
            key=lambda t: (t.priority, t.start_minutes()),
        )

        placed: List[tuple[int, int]] = []  # (start, end) intervals already scheduled
        entries: List[PlanEntry] = []
        for task in candidates:
            duration = task.duration_minutes
            requested = task.start_minutes()
            start = requested
            for busy_start, busy_end in sorted(placed):
                if start + duration <= busy_start:
                    break
                if start < busy_end:
                    start = busy_end
            placed.append((start, start + duration))

            scheduled = minutes_to_time(start)
            original_time = task.time
            was_moved = start != requested
            if was_moved:
                reason = (
                    f"Priority {task.priority}: requested {original_time} was occupied, "
                    f"moved to the next free slot at {scheduled}."
                )
            else:
                reason = f"Priority {task.priority}: placed at requested time {scheduled}."

            if apply:
                task.change_time(scheduled)

            entries.append(
                PlanEntry(
                    activity=task,
                    scheduled_time=scheduled,
                    original_time=original_time,
                    was_moved=was_moved,
                    reason=reason,
                )
            )

        entries.sort(key=lambda e: time_to_minutes(e.scheduled_time))
        return entries

    def explain_schedule(self, date: str) -> List[str]:
        """Return human-readable lines explaining the computed plan for a date.

        Each line states when a task is scheduled, for which pet, and why it
        landed in that slot. Intended for direct display to the owner.
        """
        plan = self.build_plan(date)
        if not plan:
            return [f"No tasks scheduled for {date}."]

        lines: List[str] = []
        for entry in plan:
            a = entry.activity
            lines.append(
                f"{entry.scheduled_time} | {a.pet_name} — {a.description} "
                f"({a.type}): {entry.reason}"
            )
        return lines

    def check_allergy_conflicts(self, date: Optional[str] = None) -> List[str]:
        """Warn when a feeding task's description mentions one of the pet's allergens.

        Scans feeding activities (optionally limited to `date`) and cross-checks
        each against the target pet's `allergies` list. Returns a warning per
        match; an empty list means nothing risky was found. Never raises.
        """
        tasks = self.get_tasks_by_date(date) if date else self.get_all_tasks()

        warnings: List[str] = []
        for task in tasks:
            if task.type != "feeding":
                continue
            pet = self._find_pet(task.pet_name)
            if pet is None:
                continue
            for allergen in pet.allergies:
                if allergen and allergen.lower() in task.description.lower():
                    warnings.append(
                        f"⚠️ Allergy risk on {task.date}: feeding '{task.description}' "
                        f"for {pet.name} mentions listed allergen '{allergen}'."
                    )
        return warnings

    def assign_caretakers(self, date: str) -> List[tuple[Activity, Optional[str]]]:
        """Assign each unassigned task on a date to an available caretaker.

        Available caretakers are distributed round-robin across the day's tasks.
        Tasks that already name a caretaker are left as-is. Returns a list of
        (task, caretaker_name) pairs; caretaker_name is None when no caretaker
        was available to take a task.
        """
        tasks = self.get_daily_schedule(date)
        available = [c for c in self.caretakers if c.availability]

        assignments: List[tuple[Activity, Optional[str]]] = []
        cursor = 0
        for task in tasks:
            if task.caretaker_name:
                assignments.append((task, task.caretaker_name))
                continue
            if not available:
                assignments.append((task, None))
                continue

            caretaker = available[cursor % len(available)]
            task.caretaker_name = caretaker.name
            pet = self._find_pet(task.pet_name)
            if pet is not None:
                caretaker.add_assignment(pet)
            assignments.append((task, caretaker.name))
            cursor += 1

        return assignments

    # ------------------------------------------------------------------
    # Staffing engine — matches tasks to employees by skill, shift, and
    # owner preference.
    # ------------------------------------------------------------------

    def add_employee(self, employee: Employee) -> None:
        """Register an employee with the scheduler, avoiding duplicates."""
        if employee not in self.employees:
            self.employees.append(employee)

    def get_employee(self, name: str) -> Optional[Employee]:
        """Return the employee with the given name, or None."""
        return next((e for e in self.employees if e.name == name), None)

    def qualified_employees(self, task_type: str) -> List[Employee]:
        """Return every employee whose skills cover the given task type."""
        return [e for e in self.employees if e.can_do(task_type)]

    def available_employees(
        self, date: str, time: str, duration: int, task_type: str
    ) -> List[Employee]:
        """Return employees qualified for the task AND free at exactly this time."""
        start = time_to_minutes(time)
        return [
            e for e in self.qualified_employees(task_type)
            if e.is_free(date, start, duration)
        ]

    def suggest_options(
        self,
        date: str,
        task_type: str,
        duration: int,
        after: str = "08:00",
        limit: int = 5,
    ) -> List[Tuple[Employee, str]]:
        """Suggest (employee, earliest 'HH:MM') openings for a prospective task.

        Used live during intake: for each qualified staffer, find their next
        opening at or after `after`, then rank by earliest slot (ties go to
        whoever has the lighter workload). Employees who are off or fully
        booked simply don't appear.
        """
        options: List[Tuple[Employee, str]] = []
        after_min = time_to_minutes(after)
        for employee in self.qualified_employees(task_type):
            slot = employee.next_free_slot(date, duration, after_min)
            if slot is not None:
                options.append((employee, minutes_to_time(slot)))
        options.sort(
            key=lambda pair: (
                time_to_minutes(pair[1]),
                pair[0].minutes_assigned(date),
                pair[0].name,
            )
        )
        return options[:limit]

    def build_staffed_schedule(self, date: str) -> List[StaffedEntry]:
        """Assign every pending task on a date to a staffer and a start time.

        The engine rebuilds the whole day from scratch (existing assignments
        for the date are cleared first, so re-running never double-books).
        Tasks are handled highest-priority first; for each one it:

        1. Tries the owner's preferred staffer, if named and qualified —
           at the requested time, or their next opening that day.
        2. Otherwise considers every qualified staffer and picks whoever can
           start the task earliest (ties go to the least-loaded person).
        3. Never books a pet in two places at once — the pet's already-placed
           tasks are treated as busy blocks for every candidate staffer.
        4. If nobody qualified has an opening, the task is returned unassigned
           with an explanation, so a human can resolve it.

        Returns StaffedEntry objects sorted by scheduled time (unassigned
        tasks last), each carrying the reasoning behind the decision.
        """
        # Wipe this date's bookings so re-running is idempotent.
        for employee in self.employees:
            employee.assignments = [
                a for a in employee.assignments if a.date != date
            ]
        tasks = [t for t in self.get_tasks_by_date(date) if not t.is_complete]
        for task in tasks:
            task.caretaker_name = ""

        tasks.sort(key=lambda t: (t.priority, t.start_minutes(), t.pet_name))

        pet_busy: Dict[str, List[Tuple[int, int]]] = {}
        entries: List[StaffedEntry] = []

        for task in tasks:
            duration = task.duration_minutes
            requested = task.start_minutes()
            original_time = task.time
            blocked = list(pet_busy.get(task.pet_name, []))

            preferred = (
                self.get_employee(task.preferred_employee)
                if task.preferred_employee else None
            )
            preference_honored: Optional[bool] = None if preferred is None else False

            notes: List[str] = []
            choice: Optional[Employee] = None
            start: Optional[int] = None

            # Step 1 — honor the owner's preference when possible.
            if preferred is not None:
                if not preferred.can_do(task.type):
                    notes.append(
                        f"{preferred.name} was requested but doesn't handle "
                        f"{task.type} tasks"
                    )
                else:
                    slot = preferred.next_free_slot(date, duration, requested, blocked)
                    if slot is None:
                        notes.append(
                            f"{preferred.name} was requested but has no opening "
                            f"after {original_time}"
                        )
                    else:
                        choice, start = preferred, slot
                        preference_honored = True

            # Step 2 — otherwise, earliest opening among qualified staff.
            if choice is None:
                best_key = None
                for employee in self.qualified_employees(task.type):
                    slot = employee.next_free_slot(date, duration, requested, blocked)
                    if slot is None:
                        continue
                    key = (slot, employee.minutes_assigned(date), employee.name)
                    if best_key is None or key < best_key:
                        best_key, choice, start = key, employee, slot

            # Step 4 — nobody can take it: report, don't guess.
            if choice is None or start is None:
                fallback = (
                    f"No one on staff who handles {task.type} has an opening "
                    f"on {date}."
                )
                entries.append(
                    StaffedEntry(
                        activity=task,
                        employee_name=None,
                        scheduled_time=None,
                        original_time=original_time,
                        was_moved=False,
                        preference_honored=preference_honored,
                        reason="; ".join(notes) + (" — " if notes else "") + fallback,
                    )
                )
                continue

            # Commit the booking.
            scheduled = minutes_to_time(start)
            was_moved = start != requested
            task.change_time(scheduled)
            task.caretaker_name = choice.name
            choice.assignments.append(task)
            pet_busy.setdefault(task.pet_name, []).append((start, start + duration))

            if preference_honored:
                if was_moved:
                    reason = (
                        f"{choice.name} was requested by the owner; their next "
                        f"opening is {scheduled} (asked for {original_time})."
                    )
                else:
                    reason = (
                        f"{choice.name} was requested by the owner and is free "
                        f"at {scheduled}."
                    )
            else:
                base = (
                    f"{choice.name} handles {task.type} and can start at "
                    f"{scheduled}"
                    + ("" if not was_moved else f" (requested {original_time} wasn't open)")
                    + "."
                )
                reason = ("; ".join(notes) + " — " if notes else "") + base

            entries.append(
                StaffedEntry(
                    activity=task,
                    employee_name=choice.name,
                    scheduled_time=scheduled,
                    original_time=original_time,
                    was_moved=was_moved,
                    preference_honored=preference_honored,
                    reason=reason,
                )
            )

        entries.sort(
            key=lambda e: (e.scheduled_time is None, e.scheduled_time or "")
        )
        return entries

    def unassigned_tasks(self, date: str) -> List[Activity]:
        """Return the date's pending tasks that have no staffer assigned."""
        return [
            t for t in self.get_tasks_by_date(date)
            if not t.is_complete and not t.caretaker_name
        ]

    def _find_pet(self, pet_name: str) -> Optional[Pet]:
        """Return the first pet matching the given name across all owners."""
        for owner in self.owners:
            for pet in owner.pets:
                if pet.name == pet_name:
                    return pet
        return None
