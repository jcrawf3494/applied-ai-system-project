"""Unit tests for the PawPal+ scheduling logic in pawpal_system.py.

Run with:  python -m pytest tests_pawpal.py -v

Coverage is grouped by feature, mirroring the sections in pawpal_system.py:
  - task completion + auto-recurrence (daily/weekly next occurrence)
  - changing a task's time
  - sorting a day by time
  - Idea 1: duration-aware (interval) conflict detection
  - Idea 2: priority-based plan building (build_plan)
  - Idea 3: free-slot finding (find_next_free_slot)
  - Idea 4: plan explanation (explain_schedule)
  - Idea 5: allergy checks and caretaker assignment

``make_scheduler_with_pets`` is a shared fixture-style helper that returns a
Scheduler pre-loaded with one owner and two pets (Biscuit, Luna).
"""
import pytest
from pawpal_system import Activity, Pet, Owner, Scheduler, Caretaker


def make_scheduler_with_pets():
    """Build an Owner with two pets registered in a Scheduler, for reuse in tests."""
    owner = Owner(name="Maria", contact_info="m@e.com", payment_info="Visa")
    biscuit = Pet(name="Biscuit", breed="Beagle")
    luna = Pet(name="Luna", breed="Husky")
    owner.link_owner_to_pet(biscuit)
    owner.link_owner_to_pet(luna)
    scheduler = Scheduler()
    scheduler.add_owner(owner)
    return scheduler, biscuit, luna


def test_mark_complete_changes_status():
    task = Activity(
        type="walk",
        description="Morning walk",
        date="2026-07-02",
        time="08:00",
        pet_name="Biscuit",
    )
    assert task.is_complete is False
    assert task.status == "pending"

    task.mark_complete()

    assert task.is_complete is True
    assert task.status == "complete"


def test_add_activity_increases_pet_task_count():
    pet = Pet(name="Luna", breed="Husky")
    assert len(pet.activities) == 0

    task = Activity(
        type="feeding",
        description="Lunch feeding",
        date="2026-07-02",
        time="12:00",
        pet_name="Luna",
    )
    pet.add_activity(task)

    assert len(pet.activities) == 1


# --- Feature 1: mark an item on the schedule complete (via the Scheduler) ---

def test_scheduler_mark_task_complete_sets_flags():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity(
        type="walk",
        description="Morning walk",
        date="2026-07-02",
        time="08:00",
        frequency="one-time",
        pet_name="Biscuit",
    )
    biscuit.add_activity(task)

    scheduler.mark_task_complete(task)

    assert task.is_complete is True
    assert task.status == "complete"


def test_one_time_task_creates_no_next_occurrence():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity(
        type="pickup",
        description="Daycare pickup",
        date="2026-07-02",
        time="17:00",
        frequency="one-time",
        pet_name="Biscuit",
    )
    biscuit.add_activity(task)

    result = scheduler.mark_task_complete(task)

    assert result is None
    assert len(biscuit.activities) == 1


# --- Feature 2: change the time on an item in the schedule ---

def test_change_time_on_activity():
    task = Activity(
        type="feeding",
        description="Lunch",
        date="2026-07-02",
        time="12:00",
        pet_name="Luna",
    )
    task.change_time("13:30")
    assert task.time == "13:30"


def test_scheduler_change_task_time():
    scheduler, _, luna = make_scheduler_with_pets()
    task = Activity(
        type="feeding",
        description="Lunch",
        date="2026-07-02",
        time="12:00",
        pet_name="Luna",
    )
    luna.add_activity(task)

    scheduler.change_task_time(task, "09:15")
    assert task.time == "09:15"


# --- Feature 3: sort the schedule by time using a lambda on HH:MM ---

def test_sort_tasks_by_time():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    late = Activity("walk", "Afternoon walk", "2026-07-02", "15:30", pet_name="Biscuit")
    early = Activity("feeding", "Breakfast", "2026-07-02", "08:00", pet_name="Luna")
    midday = Activity("walk", "Noon walk", "2026-07-02", "12:00", pet_name="Luna")
    biscuit.add_activity(late)
    luna.add_activity(early)
    luna.add_activity(midday)

    ordered = scheduler.sort_tasks_by_time([late, early, midday])
    assert [t.time for t in ordered] == ["08:00", "12:00", "15:30"]


def test_get_daily_schedule_is_sorted_by_time():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Afternoon", "2026-07-02", "15:30", pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Breakfast", "2026-07-02", "08:00", pet_name="Luna"))

    ordered = scheduler.get_daily_schedule("2026-07-02")
    assert [t.time for t in ordered] == ["08:00", "15:30"]


# --- Feature 4: recurring tasks auto-create the next occurrence on completion ---

def test_daily_task_creates_next_day_occurrence():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity(
        type="walk",
        description="Morning walk",
        date="2026-07-02",
        time="08:00",
        frequency="daily",
        pet_name="Biscuit",
    )
    biscuit.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task is not None
    assert next_task.date == "2026-07-03"        # today + 1 day via timedelta
    assert next_task.time == "08:00"
    assert next_task.frequency == "daily"
    assert next_task.is_complete is False
    assert next_task.status == "pending"
    assert next_task in biscuit.activities
    assert len(biscuit.activities) == 2


def test_daily_task_rolls_over_month_boundary():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    task = Activity(
        type="walk",
        description="Morning walk",
        date="2026-07-31",
        time="08:00",
        frequency="daily",
        pet_name="Biscuit",
    )
    biscuit.add_activity(task)

    next_task = scheduler.mark_task_complete(task)
    assert next_task.date == "2026-08-01"


def test_weekly_task_creates_next_week_occurrence():
    scheduler, _, luna = make_scheduler_with_pets()
    task = Activity(
        type="grooming",
        description="Weekly brush",
        date="2026-07-02",
        time="10:00",
        frequency="weekly",
        pet_name="Luna",
    )
    luna.add_activity(task)

    next_task = scheduler.mark_task_complete(task)

    assert next_task is not None
    assert next_task.date == "2026-07-09"        # today + 7 days via timedelta
    assert next_task.frequency == "weekly"
    assert next_task in luna.activities


def test_create_next_occurrence_returns_none_for_one_time():
    task = Activity(
        type="vet",
        description="Annual checkup",
        date="2026-07-02",
        time="14:00",
        frequency="one-time",
        pet_name="Luna",
    )
    assert task.create_next_occurrence() is None


# --- Feature 5: lightweight conflict detection ---

def test_detect_conflicts_flags_same_time_across_pets():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Morning walk", "2026-07-02", "15:30", pet_name="Biscuit"))
    luna.add_activity(Activity("walk", "Park walk", "2026-07-02", "15:30", pet_name="Luna"))

    warnings = scheduler.detect_conflicts("2026-07-02")

    assert len(warnings) == 1
    assert "15:30" in warnings[0]
    assert "Biscuit" in warnings[0]
    assert "Luna" in warnings[0]


def test_detect_conflicts_flags_same_pet_double_booking():
    scheduler, _, luna = make_scheduler_with_pets()
    luna.add_activity(Activity("walk", "Walk", "2026-07-02", "09:00", pet_name="Luna"))
    luna.add_activity(Activity("feeding", "Feed", "2026-07-02", "09:00", pet_name="Luna"))

    warnings = scheduler.detect_conflicts("2026-07-02")
    assert len(warnings) == 1
    assert "09:00" in warnings[0]


def test_detect_conflicts_returns_empty_when_no_overlap():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Morning walk", "2026-07-02", "08:00", pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Lunch", "2026-07-02", "12:00", pet_name="Luna"))

    warnings = scheduler.detect_conflicts("2026-07-02")
    assert warnings == []


# --- Idea 1: duration-aware (interval) conflict detection ---

def test_activity_end_time_and_overlaps():
    a = Activity("walk", "Long walk", "2026-07-02", "08:00", duration_minutes=60, pet_name="Biscuit")
    b = Activity("feeding", "Snack", "2026-07-02", "08:30", duration_minutes=15, pet_name="Luna")
    c = Activity("vet", "Checkup", "2026-07-02", "09:00", duration_minutes=30, pet_name="Luna")

    assert a.end_time() == "09:00"
    assert a.overlaps(b) is True        # 08:00-09:00 overlaps 08:30-08:45
    assert a.overlaps(c) is False       # 08:00-09:00 is adjacent to 09:00-09:30 (half-open)


def test_detect_conflicts_flags_partial_interval_overlap():
    # Different start times, but durations cause an overlap the old exact-match logic missed.
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Long walk", "2026-07-02", "08:00", duration_minutes=60, pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Snack", "2026-07-02", "08:30", duration_minutes=15, pet_name="Luna"))

    warnings = scheduler.detect_conflicts("2026-07-02")
    assert len(warnings) == 1
    assert "08:00" in warnings[0] and "08:30" in warnings[0]


def test_detect_conflicts_adjacent_tasks_do_not_overlap():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Walk", "2026-07-02", "08:00", duration_minutes=30, pet_name="Biscuit"))
    biscuit.add_activity(Activity("feeding", "Feed", "2026-07-02", "08:30", duration_minutes=30, pet_name="Biscuit"))

    assert scheduler.detect_conflicts("2026-07-02") == []


# --- Idea 3: find_next_free_slot ---

def test_find_next_free_slot_returns_gap_after_busy_interval():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Walk", "2026-07-02", "08:00", duration_minutes=60, pet_name="Biscuit"))

    # A 30-min task requested from 08:00 can't start until the 08:00-09:00 walk ends.
    assert scheduler.find_next_free_slot("2026-07-02", 30, after_time="08:00") == "09:00"


def test_find_next_free_slot_when_empty_returns_requested_time():
    scheduler, _, _ = make_scheduler_with_pets()
    assert scheduler.find_next_free_slot("2026-07-02", 30, after_time="07:15") == "07:15"


# --- Idea 2: priority-based plan builder ---

def test_build_plan_keeps_higher_priority_at_requested_time():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    # Both want 09:00; the priority-1 task should keep it, the priority-4 task moves.
    biscuit.add_activity(Activity("vet", "Urgent vet", "2026-07-02", "09:00", duration_minutes=30, priority=1, pet_name="Biscuit"))
    luna.add_activity(Activity("walk", "Casual walk", "2026-07-02", "09:00", duration_minutes=30, priority=4, pet_name="Luna"))

    plan = scheduler.build_plan("2026-07-02")
    by_desc = {e.activity.description: e for e in plan}

    assert by_desc["Urgent vet"].scheduled_time == "09:00"
    assert by_desc["Urgent vet"].was_moved is False
    assert by_desc["Casual walk"].scheduled_time == "09:30"   # pushed past the vet
    assert by_desc["Casual walk"].was_moved is True


def test_build_plan_does_not_mutate_original_activity_times():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    walk = Activity("walk", "Casual walk", "2026-07-02", "09:00", duration_minutes=30, priority=4, pet_name="Luna")
    biscuit.add_activity(Activity("vet", "Urgent vet", "2026-07-02", "09:00", duration_minutes=30, priority=1, pet_name="Biscuit"))
    luna.add_activity(walk)

    scheduler.build_plan("2026-07-02")
    assert walk.time == "09:00"   # plan is a proposal; originals untouched


# --- Idea 4: explain_schedule ---

def test_explain_schedule_produces_a_line_per_task():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("vet", "Urgent vet", "2026-07-02", "09:00", priority=1, pet_name="Biscuit"))
    luna.add_activity(Activity("walk", "Casual walk", "2026-07-02", "09:00", priority=4, pet_name="Luna"))

    lines = scheduler.explain_schedule("2026-07-02")
    assert len(lines) == 2
    assert any("Urgent vet" in line for line in lines)
    assert any("Casual walk" in line for line in lines)


def test_explain_schedule_empty_day():
    scheduler, _, _ = make_scheduler_with_pets()
    lines = scheduler.explain_schedule("2026-07-02")
    assert lines == ["No tasks scheduled for 2026-07-02."]


# --- Idea 5: allergy-aware checks ---

def test_check_allergy_conflicts_flags_matching_feeding():
    owner = Owner("Maria", "m@e.com", "Visa")
    luna = Pet("Luna", "Husky", allergies=["chicken"])
    owner.link_owner_to_pet(luna)
    scheduler = Scheduler()
    scheduler.add_owner(owner)
    luna.add_activity(Activity("feeding", "Chicken and rice bowl", "2026-07-02", "12:00", pet_name="Luna"))

    warnings = scheduler.check_allergy_conflicts("2026-07-02")
    assert len(warnings) == 1
    assert "chicken" in warnings[0].lower()


def test_check_allergy_conflicts_ignores_safe_feeding_and_non_feeding():
    owner = Owner("Maria", "m@e.com", "Visa")
    luna = Pet("Luna", "Husky", allergies=["chicken"])
    owner.link_owner_to_pet(luna)
    scheduler = Scheduler()
    scheduler.add_owner(owner)
    luna.add_activity(Activity("feeding", "Beef dinner", "2026-07-02", "18:00", pet_name="Luna"))
    luna.add_activity(Activity("walk", "Chicken-themed park walk", "2026-07-02", "08:00", pet_name="Luna"))

    assert scheduler.check_allergy_conflicts("2026-07-02") == []


# --- Idea 5: caretaker assignment ---

def test_assign_caretakers_round_robin_over_available():
    scheduler, biscuit, luna = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Walk", "2026-07-02", "08:00", pet_name="Biscuit"))
    luna.add_activity(Activity("feeding", "Feed", "2026-07-02", "12:00", pet_name="Luna"))

    scheduler.add_caretaker(Caretaker(name="Alex", contact_info="a@e.com", availability=True))
    scheduler.add_caretaker(Caretaker(name="Sam", contact_info="s@e.com", availability=True))

    assignments = scheduler.assign_caretakers("2026-07-02")
    assigned_names = [name for _, name in assignments]
    assert assigned_names == ["Alex", "Sam"]           # round-robin, in time order
    # Assignment is written back onto the tasks.
    assert all(task.caretaker_name for task, _ in assignments)


def test_assign_caretakers_skips_unavailable_and_reports_none():
    scheduler, biscuit, _ = make_scheduler_with_pets()
    biscuit.add_activity(Activity("walk", "Walk", "2026-07-02", "08:00", pet_name="Biscuit"))
    scheduler.add_caretaker(Caretaker(name="Alex", contact_info="a@e.com", availability=False))

    assignments = scheduler.assign_caretakers("2026-07-02")
    assert assignments[0][1] is None                   # no available caretaker
