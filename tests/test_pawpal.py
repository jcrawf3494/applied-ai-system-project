"""Automated test suite for the PawPal+ scheduler (pawpal_system.py).

Run from the project root with:

    python -m pytest tests/ -v

The suite is organized around the three behaviors the assignment calls out,
with a "happy path" (everything works) and "edge cases" (pet with no tasks,
two tasks at the exact same time, boundary rollovers) block for each:

  1. Sorting Correctness  — tasks come back in chronological order.
  2. Recurrence Logic     — completing a daily task spawns the next day's task.
  3. Conflict Detection   — duplicate / overlapping times are flagged.

``make_scheduler_with_pets`` returns a Scheduler pre-loaded with one owner and
two pets (Biscuit, Luna) so each test starts from a known state.
"""
import pytest

from pawpal_system import Activity, Owner, Pet, Scheduler


DATE = "2026-07-02"


def make_scheduler_with_pets():
    """Return (scheduler, biscuit, luna) with both pets registered to one owner."""
    owner = Owner(name="Maria", contact_info="m@e.com", payment_info="Visa")
    biscuit = Pet(name="Biscuit", breed="Beagle")
    luna = Pet(name="Luna", breed="Husky")
    owner.link_owner_to_pet(biscuit)
    owner.link_owner_to_pet(luna)
    scheduler = Scheduler()
    scheduler.add_owner(owner)
    return scheduler, biscuit, luna


# ===========================================================================
# 1. SORTING CORRECTNESS — tasks are returned in chronological order
# ===========================================================================

def test_sort_returns_chronological_order():
    """Happy path: out-of-order tasks come back earliest-first."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    late = Activity("walk", "Afternoon walk", DATE, "15:30", pet_name="Biscuit")
    early = Activity("feeding", "Breakfast", DATE, "08:00", pet_name="Luna")
    midday = Activity("walk", "Noon walk", DATE, "12:00", pet_name="Luna")

    ordered = scheduler.sort_tasks_by_time([late, early, midday])

    assert [t.time for t in ordered] == ["08:00", "12:00", "15:30"]


def test_get_daily_schedule_is_sorted_by_time():
    """Happy path: the day's schedule is sorted even if added out of order."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Afternoon", DATE, "15:30", pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Breakfast", DATE, "08:00", pet_name="Luna"))

    ordered = scheduler.get_daily_schedule(DATE)

    assert [t.time for t in ordered] == ["08:00", "15:30"]


def test_sort_handles_midnight_and_late_night_boundaries():
    """Edge case: 00:00 sorts first and 23:59 sorts last."""
    scheduler, _, _ = make_scheduler_with_pets()
    midnight = Activity("feeding", "Midnight snack", DATE, "00:00", pet_name="Luna")
    late = Activity("walk", "Last call", DATE, "23:59", pet_name="Luna")
    noon = Activity("walk", "Noon", DATE, "12:00", pet_name="Luna")

    ordered = scheduler.sort_tasks_by_time([late, noon, midnight])

    assert [t.time for t in ordered] == ["00:00", "12:00", "23:59"]


def test_sort_empty_list_returns_empty():
    """Edge case: a pet/day with no tasks sorts to an empty list, no error."""
    scheduler, _, _ = make_scheduler_with_pets()
    assert scheduler.sort_tasks_by_time([]) == []
    assert scheduler.get_daily_schedule(DATE) == []


def test_sort_single_task_returns_that_task():
    """Edge case: one task sorts to a one-element list."""
    scheduler, _, _ = make_scheduler_with_pets()
    only = Activity("vet", "Checkup", DATE, "10:00", pet_name="Luna")

    ordered = scheduler.sort_tasks_by_time([only])

    assert ordered == [only]


def test_sort_is_stable_for_equal_times():
    """Edge case: two tasks at the exact same time keep their input order."""
    scheduler, _, _ = make_scheduler_with_pets()
    first = Activity("walk", "Walk A", DATE, "09:00", pet_name="Biscuit")
    second = Activity("feeding", "Feed B", DATE, "09:00", pet_name="Luna")

    ordered = scheduler.sort_tasks_by_time([first, second])

    # Python's sort is stable, so equal keys preserve original order.
    assert ordered == [first, second]


# ===========================================================================
# 2. RECURRENCE LOGIC — completing a daily task creates the next day's task
# ===========================================================================

def test_daily_task_creates_next_day_occurrence():
    """Happy path: completing a daily task spawns a pending task for the next day."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity("walk", "Morning walk", DATE, "08:00",
                    frequency="daily", pet_name="Biscuit")
    biscuit.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task is not None
    assert next_task.date == "2026-07-03"          # DATE + 1 day
    assert next_task.time == "08:00"               # same time carried over
    assert next_task.frequency == "daily"          # still recurring
    assert next_task.is_complete is False          # the new one is fresh
    assert next_task.status == "pending"
    assert next_task in biscuit.activities         # attached to the same pet
    assert len(biscuit.activities) == 2            # original + next occurrence


def test_weekly_task_creates_next_week_occurrence():
    """Happy path: a weekly task advances by 7 days on completion."""
    scheduler, _, luna = make_scheduler_with_pets()
    task = Activity("grooming", "Weekly brush", DATE, "10:00",
                    frequency="weekly", pet_name="Luna")
    luna.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task is not None
    assert next_task.date == "2026-07-09"          # DATE + 7 days
    assert next_task.frequency == "weekly"
    assert next_task in luna.activities


def test_one_time_task_creates_no_next_occurrence():
    """Edge case: completing a one-time task produces no follow-up."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity("pickup", "Daycare pickup", DATE, "17:00",
                    frequency="one-time", pet_name="Biscuit")
    biscuit.add_activity(task)

    result = scheduler.mark_task_complete(task)

    assert result is None
    assert task.is_complete is True                # still marked done
    assert len(biscuit.activities) == 1            # nothing new added


def test_daily_task_rolls_over_month_boundary():
    """Edge case: the day after Jul 31 is Aug 1, not Jul 32."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity("walk", "Morning walk", "2026-07-31", "08:00",
                    frequency="daily", pet_name="Biscuit")
    biscuit.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task.date == "2026-08-01"


def test_daily_task_rolls_over_year_boundary():
    """Edge case: the day after Dec 31 is Jan 1 of the next year."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity("walk", "NYE walk", "2026-12-31", "08:00",
                    frequency="daily", pet_name="Biscuit")
    biscuit.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task.date == "2027-01-01"


def test_recurrence_chains_across_multiple_completions():
    """Edge case: completing the spawned task keeps advancing the series."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    day1 = Activity("walk", "Daily walk", DATE, "08:00",
                    frequency="daily", pet_name="Biscuit")
    biscuit.add_activity(day1)

    day2 = scheduler.mark_task_complete(day1)
    day3 = scheduler.mark_task_complete(day2)

    assert day2.date == "2026-07-03"
    assert day3.date == "2026-07-04"
    assert len(biscuit.activities) == 3            # original + two spawned


# ===========================================================================
# 3. CONFLICT DETECTION — duplicate / overlapping times are flagged
# ===========================================================================

def test_detect_conflicts_flags_two_tasks_at_exact_same_time():
    """Happy path (core): two tasks at the exact same time are flagged once."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Morning walk", DATE, "15:30", pet_name="Biscuit"))
    luna.add_activity(Activity("walk", "Park walk", DATE, "15:30", pet_name="Luna"))

    warnings = scheduler.detect_conflicts(DATE)

    assert len(warnings) == 1
    assert "15:30" in warnings[0]
    assert "Biscuit" in warnings[0]
    assert "Luna" in warnings[0]


def test_detect_conflicts_flags_same_pet_double_booking():
    """Happy path: one pet booked twice at the same time is a conflict."""
    scheduler, _, luna = make_scheduler_with_pets()
    luna.add_activity(Activity("walk", "Walk", DATE, "09:00", pet_name="Luna"))
    luna.add_activity(Activity("feeding", "Feed", DATE, "09:00", pet_name="Luna"))

    warnings = scheduler.detect_conflicts(DATE)

    assert len(warnings) == 1
    assert "09:00" in warnings[0]


def test_detect_conflicts_flags_partial_interval_overlap():
    """Edge case: different start times still overlap once durations are considered."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    # 08:00-09:00 walk overlaps an 08:30-08:45 snack.
    biscuit.add_activity(Activity("walk", "Long walk", DATE, "08:00",
                                  duration_minutes=60, pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Snack", DATE, "08:30",
                               duration_minutes=15, pet_name="Luna"))

    warnings = scheduler.detect_conflicts(DATE)

    assert len(warnings) == 1
    assert "08:00" in warnings[0] and "08:30" in warnings[0]


def test_detect_conflicts_adjacent_tasks_do_not_overlap():
    """Edge case: back-to-back tasks (08:00-08:30, 08:30-09:00) do NOT conflict."""
    scheduler, biscuit, _ = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Walk", DATE, "08:00",
                                  duration_minutes=30, pet_name="Biscuit"))
    biscuit.add_activity(Activity("feeding", "Feed", DATE, "08:30",
                                  duration_minutes=30, pet_name="Biscuit"))

    # Half-open intervals: the end of one exactly meeting the next is fine.
    assert scheduler.detect_conflicts(DATE) == []


def test_detect_conflicts_returns_empty_when_no_overlap():
    """Edge case: well-separated tasks produce no warnings."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Morning walk", DATE, "08:00", pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Lunch", DATE, "12:00", pet_name="Luna"))

    assert scheduler.detect_conflicts(DATE) == []


def test_detect_conflicts_empty_day_and_single_task():
    """Edge case: a pet with no tasks (and a lone task) can never conflict."""
    scheduler, biscuit, _ = make_scheduler_with_pets()

    # No tasks at all.
    assert scheduler.detect_conflicts(DATE) == []

    # Exactly one task — nothing to overlap with.
    biscuit.add_activity(Activity("vet", "Checkup", DATE, "10:00", pet_name="Biscuit"))
    assert scheduler.detect_conflicts(DATE) == []


def test_detect_conflicts_three_overlapping_tasks_flag_each_pair():
    """Edge case: three mutually overlapping tasks yield all 3 pairwise warnings."""
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "A", DATE, "09:00",
                                  duration_minutes=60, pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "B", DATE, "09:15",
                               duration_minutes=60, pet_name="Luna"))
    luna.add_activity(Activity("grooming", "C", DATE, "09:30",
                               duration_minutes=60, pet_name="Luna"))

    warnings = scheduler.detect_conflicts(DATE)

    # Pairs (A,B), (A,C), (B,C) all overlap → 3 warnings.
    assert len(warnings) == 3
