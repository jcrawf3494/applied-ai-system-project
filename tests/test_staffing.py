"""Tests for the PawPal+ staffing engine (Employee + Scheduler staffing methods).

Run from the project root with:

    python -m pytest tests/ -v

Covers the behaviors the staffing feature promises:

  1. Availability     — shift windows and existing bookings are respected.
  2. Skills           — tasks only go to employees qualified for them.
  3. Preferences      — the owner's requested staffer wins when possible,
                        with a graceful, explained fallback when not.
  4. Safety           — no employee double-bookings, no pet in two places
                        at once, unstaffable tasks come back flagged.
  5. Suggestions      — intake-time hints list who's open and when.
"""
from pawpal_system import Activity, Employee, Owner, Pet, Scheduler

DATE = "2026-08-03"  # a Monday — matches the 'mon' shift keys below


def make_world():
    """Scheduler with one owner/pet and two staffers: a walker and a groomer."""
    scheduler = Scheduler()
    owner = Owner(name="Maria", contact_info="m@e.com", payment_info="Visa")
    pet = Pet(name="Biscuit", breed="Beagle")
    owner.link_owner_to_pet(pet)
    scheduler.add_owner(owner)

    walker = Employee(
        name="Mari", role="Walker", skills=["walk", "feeding"],
        shifts={"mon": [("08:00", "16:00")]},
    )
    groomer = Employee(
        name="Sam", role="Groomer", skills=["grooming"],
        shifts={"mon": [("09:00", "17:00")]},
    )
    scheduler.add_employee(walker)
    scheduler.add_employee(groomer)
    return scheduler, pet, walker, groomer


def add_task(pet, task_type, time, priority=3, duration=30, preferred=""):
    task = Activity(
        type=task_type, description=f"{task_type} task", date=DATE, time=time,
        duration_minutes=duration, priority=priority, preferred_employee=preferred,
    )
    pet.add_activity(task)
    return task


# ===========================================================================
# 1. AVAILABILITY — shifts and bookings are respected
# ===========================================================================

def test_task_assigned_at_requested_time_when_free():
    scheduler, pet, walker, _ = make_world()
    add_task(pet, "walk", "09:00")

    entries = scheduler.build_staffed_schedule(DATE)

    assert len(entries) == 1
    assert entries[0].employee_name == "Mari"
    assert entries[0].scheduled_time == "09:00"
    assert entries[0].was_moved is False


def test_task_before_shift_start_is_moved_to_shift_start():
    scheduler, pet, walker, _ = make_world()
    add_task(pet, "walk", "07:00")  # Mari starts at 08:00

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name == "Mari"
    assert entries[0].scheduled_time == "08:00"
    assert entries[0].was_moved is True


def test_task_that_cannot_fit_in_any_shift_is_unassigned():
    scheduler, pet, _, _ = make_world()
    # 300 minutes never fits: requested at 15:00, Mari's shift ends at 16:00,
    # and no earlier retry is attempted (search runs forward from the request).
    add_task(pet, "walk", "15:00", duration=300)

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name is None
    assert entries[0].scheduled_time is None
    assert "opening" in entries[0].reason.lower() or "no one" in entries[0].reason.lower()


def test_off_day_means_unassigned():
    scheduler, pet, walker, groomer = make_world()
    # Both staffers only have 'mon' shifts; a Tuesday task finds nobody.
    task = Activity(type="walk", description="Tue walk", date="2026-08-04",
                    time="09:00", pet_name="Biscuit")
    pet.activities.append(task)

    entries = scheduler.build_staffed_schedule("2026-08-04")

    assert entries[0].employee_name is None


# ===========================================================================
# 2. SKILLS — tasks only go to qualified employees
# ===========================================================================

def test_grooming_goes_to_the_groomer_not_the_walker():
    scheduler, pet, _, _ = make_world()
    add_task(pet, "grooming", "10:00")

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name == "Sam"


def test_no_qualified_staff_returns_flagged_unassigned_entry():
    scheduler, pet, _, _ = make_world()
    add_task(pet, "vet", "10:00")  # nobody has the 'vet' skill

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name is None
    assert "vet" in entries[0].reason


# ===========================================================================
# 3. PREFERENCES — honored when possible, explained when not
# ===========================================================================

def test_owner_preference_is_honored_when_qualified_and_free():
    scheduler, pet, _, _ = make_world()
    add_task(pet, "feeding", "10:00", preferred="Mari")

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name == "Mari"
    assert entries[0].preference_honored is True


def test_unqualified_preference_falls_back_with_explanation():
    scheduler, pet, _, _ = make_world()
    add_task(pet, "grooming", "10:00", preferred="Mari")  # Mari can't groom

    entries = scheduler.build_staffed_schedule(DATE)

    assert entries[0].employee_name == "Sam"          # fell back to the groomer
    assert entries[0].preference_honored is False
    assert "Mari" in entries[0].reason                # and the reason says why


def test_busy_preferred_staffer_is_waited_for_not_swapped():
    scheduler, pet, walker, _ = make_world()
    # Two walks both wanting Mari at 09:00 — the higher-priority one wins the
    # slot; the other keeps Mari but slides to her next opening.
    add_task(pet, "walk", "09:00", priority=1, preferred="Mari")
    add_task(pet, "walk", "09:00", priority=2, preferred="Mari")

    entries = scheduler.build_staffed_schedule(DATE)

    assert [e.employee_name for e in entries] == ["Mari", "Mari"]
    assert entries[0].scheduled_time == "09:00"
    assert entries[1].scheduled_time == "09:30"       # slid past the first walk
    assert entries[1].was_moved is True


# ===========================================================================
# 4. SAFETY — no double-booking of staff or pets
# ===========================================================================

def test_employee_is_never_double_booked():
    scheduler, _, walker, _ = make_world()
    owner = scheduler.owners[0]
    rex = Pet(name="Rex", breed="Lab")
    owner.link_owner_to_pet(rex)
    add_task(scheduler.owners[0].pets[0], "walk", "09:00", priority=1)
    add_task(rex, "walk", "09:00", priority=2)

    scheduler.build_staffed_schedule(DATE)

    intervals = walker.busy_intervals(DATE)
    for i, (start_a, end_a) in enumerate(intervals):
        for start_b, end_b in intervals[i + 1:]:
            assert not (start_a < end_b and start_b < end_a)


def test_pet_is_never_in_two_places_at_once():
    scheduler, pet, walker, groomer = make_world()
    # Feeding (Mari) and grooming (Sam) both requested at 10:00 for one pet —
    # different staffers are free, but the pet can't split in two.
    add_task(pet, "feeding", "10:00", priority=1, duration=30)
    add_task(pet, "grooming", "10:00", priority=2, duration=30)

    entries = scheduler.build_staffed_schedule(DATE)

    times = sorted(
        (e.activity.start_minutes(), e.activity.end_minutes()) for e in entries
    )
    assert times[0][1] <= times[1][0]  # intervals don't overlap


def test_rerunning_the_matcher_does_not_duplicate_bookings():
    scheduler, pet, walker, _ = make_world()
    add_task(pet, "walk", "09:00")

    scheduler.build_staffed_schedule(DATE)
    scheduler.build_staffed_schedule(DATE)  # idempotent re-run

    assert len([a for a in walker.assignments if a.date == DATE]) == 1


# ===========================================================================
# 5. SUGGESTIONS — intake-time availability hints
# ===========================================================================

def test_suggest_options_lists_only_qualified_staff_sorted_by_slot():
    scheduler, pet, walker, groomer = make_world()

    options = scheduler.suggest_options(DATE, "walk", 30, after="08:00")

    names = [employee.name for employee, _ in options]
    assert names == ["Mari"]                # Sam can't walk
    assert options[0][1] == "08:00"         # earliest opening on her shift


def test_suggest_options_skips_fully_booked_staff():
    scheduler, pet, walker, _ = make_world()
    # Fill Mari's whole Monday shift (08:00–16:00).
    add_task(pet, "walk", "08:00", priority=1, duration=480)
    scheduler.build_staffed_schedule(DATE)

    options = scheduler.suggest_options(DATE, "walk", 30, after="08:00")

    assert options == []
