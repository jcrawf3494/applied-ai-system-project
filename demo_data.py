"""Demo / test fixture for PawPal+ staffing.

Loads a realistic "hard day" into a Scheduler so the staffing engine has
something worth chewing on:

- 10 employees with different weekly shift patterns (early birds, closers,
  a split-shift meds tech, weekend-only cover) and different skill sets
  (only two groomers, one vet runner, two medication-certified staff).
- 10 owners with 20 pets, each pet arriving with an intake request. The
  requests are intentionally conflicting: three owners all want the same
  popular walker at 08:00, grooming demand exceeds groomer capacity, three
  vet runs land on the one vet runner, feedings mention listed allergens,
  one owner requests a staffer for a task type that staffer doesn't do,
  and one pet's tasks overlap each other.

Usage (the Streamlit app wires this to the "Load the demo day" button):

    from demo_data import load_demo
    summary = load_demo(scheduler, "2026-08-03")
"""
from __future__ import annotations
from typing import Dict, List

from pawpal_system import (
    Activity,
    DEFAULT_DURATIONS,
    Employee,
    Owner,
    Pet,
    Scheduler,
    WEEKDAY_KEYS,
)

WEEKDAYS_ONLY = ["mon", "tue", "wed", "thu", "fri"]


def _shift(start: str, end: str, days: List[str] = WEEKDAY_KEYS) -> Dict:
    """Build a shifts dict giving the same single window on each listed day."""
    return {day: [(start, end)] for day in days}


def build_demo_employees() -> List[Employee]:
    """Ten staffers with varied shifts and deliberately uneven skill coverage."""
    return [
        Employee(
            name="Marisol Vega", role="Lead handler",
            skills=["walk", "enrichment", "training", "pickup", "feeding"],
            shifts=_shift("07:00", "15:00", WEEKDAYS_ONLY),
        ),
        Employee(
            name="Sam Okafor", role="Groomer",
            skills=["grooming", "feeding"],
            shifts=_shift("09:00", "17:00", ["tue", "wed", "thu", "fri", "sat"]),
        ),
        Employee(
            name="Priya Nair", role="Groomer & trainer",
            skills=["grooming", "training", "enrichment"],
            shifts=_shift("08:00", "14:00", ["mon", "wed", "fri"]),
        ),
        Employee(
            name="Dev Chen", role="Vet runner",
            skills=["vet", "medication", "pickup", "feeding"],
            shifts=_shift("08:00", "16:00"),
        ),
        Employee(
            name="Rosa Delgado", role="Medication tech",
            # Split shift on purpose — covers early insulin and evening doses.
            skills=["medication", "feeding", "walk"],
            shifts={day: [("06:30", "10:00"), ("16:00", "20:00")] for day in WEEKDAY_KEYS},
        ),
        Employee(
            name="Jordan Blake", role="Dog walker",
            skills=["walk", "enrichment", "pickup"],
            shifts=_shift("10:00", "18:00"),
        ),
        Employee(
            name="Aiden Brooks", role="Weekend walker",
            skills=["walk", "feeding"],
            shifts={"sat": [("07:00", "19:00")], "sun": [("07:00", "19:00")],
                    "wed": [("12:00", "18:00")]},
        ),
        Employee(
            name="Nia Thompson", role="Trainer",
            skills=["training", "enrichment", "walk"],
            shifts=_shift("09:00", "17:00", ["mon", "tue", "wed", "thu"]),
        ),
        Employee(
            name="Felix Marsh", role="Daycare driver",
            skills=["pickup", "walk", "feeding"],
            shifts=_shift("07:00", "12:00"),
        ),
        Employee(
            name="Grace Lin", role="Floater",
            skills=["feeding", "enrichment", "pickup", "other"],
            shifts=_shift("08:00", "16:00", WEEKDAYS_ONLY),
        ),
    ]


# Each entry: (owner, pet kwargs, [task tuples]).
# Task tuple: (type, description, requested_time, priority, duration_or_None,
#              preferred_employee_or_"").
_DEMO_PETS = [
    ("Maria Santos",
     dict(name="Biscuit", breed="Beagle", allergies=["chicken"],
          notes="Food-motivated; check treat labels."),
     [("walk", "Morning neighborhood walk", "08:00", 1, None, "Marisol Vega"),
      ("feeding", "Chicken & rice bowl", "12:00", 2, None, "")]),          # allergy trap
    ("Maria Santos",
     dict(name="Luna", breed="Husky", allergies=[],
          notes="Reactive to other dogs — walk solo."),
     [("walk", "Solo walk, quiet route", "08:00", 1, None, "Marisol Vega")]),  # same slot + same staffer as Biscuit
    ("The Nguyen Family",
     dict(name="Mochi", breed="Shiba Inu", allergies=["beef"],
          notes="Escape artist; double-check the gate."),
     [("walk", "Loop around the park", "08:00", 2, None, "Marisol Vega")]),    # third fight for Marisol at 08:00
    ("The Nguyen Family",
     dict(name="Peanut", breed="Dachshund", allergies=[],
          notes="Senior, diabetic — insulin must be on time."),
     [("medication", "Insulin shot (morning)", "07:00", 1, None, ""),
      ("feeding", "Prescription kibble", "07:30", 1, None, ""),
      ("medication", "Insulin shot (evening)", "17:00", 1, None, "")]),        # needs the split-shift tech
    ("Jess Parker",
     dict(name="Ziggy", breed="Border Collie", allergies=[],
          notes="Needs a job to do or he invents one."),
     [("training", "Agility drills", "09:30", 2, None, "Jordan Blake")]),      # Jordan doesn't do training
    ("Jess Parker",
     dict(name="Clementine", breed="Persian cat", allergies=[],
          notes="Matted coat behind ears; gentle brushing."),
     [("grooming", "De-matting session", "09:00", 2, None, "Sam Okafor")]),
    ("Omar Haddad",
     dict(name="Waffles", breed="Corgi", allergies=["dairy"],
          notes="Sheds like a blizzard in summer."),
     [("grooming", "De-shedding treatment", "09:30", 3, None, "Sam Okafor")]), # grooming pileup on Sam
    ("Omar Haddad",
     dict(name="Onyx", breed="Great Dane", allergies=[],
          notes="Post-op knee — no stairs, short leash only."),
     [("vet", "Post-surgery recheck", "10:00", 1, None, ""),
      ("medication", "Pain meds with food", "14:00", 1, None, "")]),
    ("Tina Brooks",
     dict(name="Pippa", breed="Standard Poodle", allergies=[],
          notes="Show cut — owner is very particular."),
     [("grooming", "Full trim and bath", "10:00", 2, None, "")]),              # third grooming of the morning
    ("Tina Brooks",
     dict(name="Tank", breed="English Bulldog", allergies=[],
          notes="Overheats fast — walks before 9am only."),
     [("walk", "Early shaded walk", "07:00", 1, None, ""),
      ("feeding", "Breakfast, slow-feeder bowl", "08:00", 2, None, "")]),
    ("Ravi Patel",
     dict(name="Nori", breed="Domestic shorthair", allergies=["chicken"],
          notes="Hides under furniture; move slowly."),
     [("enrichment", "Puzzle feeder session", "11:00", 3, None, ""),
      ("feeding", "Tuna & chicken mix", "12:30", 2, None, "")]),               # allergy trap #2
    ("Ravi Patel",
     dict(name="Bruno", breed="German Shepherd", allergies=[],
          notes="Working on leash manners."),
     [("training", "Leash manners session", "13:00", 2, None, "Nia Thompson"),
      ("walk", "Cooldown walk after training", "15:00", 3, None, "")]),
    ("The Kim Household",
     dict(name="Daisy", breed="Labrador puppy", allergies=[],
          notes="Chews everything below knee height."),
     [("enrichment", "Chew-toy rotation & play", "10:30", 3, None, ""),
      ("feeding", "Puppy lunch", "11:30", 2, None, ""),
      ("walk", "Short sniffy walk", "14:00", 3, None, "")]),
    ("The Kim Household",
     dict(name="Salem", breed="Black cat", allergies=[],
          notes="Thyroid meds hidden in a treat, or no deal."),
     [("medication", "Thyroid pill (hide in treat)", "08:30", 1, None, "Dev Chen")]),
    ("Ana Flores",
     dict(name="Hazel", breed="Cavalier King Charles", allergies=[],
          notes="Separation anxiety; loves the daycare van."),
     [("pickup", "Daycare pickup", "17:00", 2, None, "")]),                    # after Felix & Dev are off
    ("Ana Flores",
     dict(name="Rocky", breed="Boxer", allergies=["grain"],
          notes="Ear infection follow-up this week."),
     [("walk", "Morning walk", "08:15", 2, None, ""),
      ("vet", "Ear infection follow-up", "11:00", 2, None, "")]),              # second vet run
    ("Marcus Webb",
     dict(name="Miso", breed="Siamese", allergies=[],
          notes="Senior, kidney diet, grazer — don't rush meals."),
     [("feeding", "Renal-diet breakfast", "09:00", 2, 20, ""),
      ("medication", "Kidney support dose", "09:15", 2, None, "")]),           # overlaps its own feeding
    ("Marcus Webb",
     dict(name="Poppy", breed="Holland Lop rabbit", allergies=[],
          notes="Nails only — no clippers near the ears."),
     [("grooming", "Nail trim", "12:00", 3, 20, "Priya Nair"),                 # Priya only works Mon/Wed/Fri
      ("enrichment", "Forage box time", "12:30", 4, None, "")]),
    ("Elaine Chu",
     dict(name="Duke", breed="Rottweiler", allergies=[],
          notes="Strong puller — experienced walker only."),
     [("walk", "Structured walk, head halter", "09:00", 2, 45, ""),
      ("training", "Impulse-control drills", "16:00", 3, None, "")]),
    ("Elaine Chu",
     dict(name="Cleo", breed="Calico", allergies=["fish"],
          notes="Carrier lives by the door — she knows what it means."),
     [("vet", "Annual vaccines", "09:00", 1, None, ""),                        # third vet run on one runner
      ("feeding", "Late breakfast", "10:00", 3, None, "")]),
]


def load_demo(scheduler: Scheduler, date: str) -> Dict[str, int]:
    """Reset the scheduler and load the full demo day onto the given date.

    Replaces any existing owners/employees, then creates every pet's intake
    request as pending activities on `date`. Returns a small summary dict
    for the UI: counts of employees, owners, pets, and tasks loaded.
    """
    scheduler.owners.clear()
    scheduler.caretakers.clear()
    scheduler.employees.clear()

    for employee in build_demo_employees():
        scheduler.add_employee(employee)

    owners: Dict[str, Owner] = {}
    task_count = 0

    for owner_name, pet_kwargs, tasks in _DEMO_PETS:
        owner = owners.get(owner_name)
        if owner is None:
            owner = Owner(name=owner_name, contact_info="on file", payment_info="on file")
            owners[owner_name] = owner
            scheduler.add_owner(owner)

        pet = Pet(**pet_kwargs)
        owner.link_owner_to_pet(pet)

        for task_type, desc, when, priority, duration, preferred in tasks:
            pet.add_activity(
                Activity(
                    type=task_type,
                    description=desc,
                    date=date,
                    time=when,
                    duration_minutes=duration or DEFAULT_DURATIONS.get(task_type, 30),
                    priority=priority,
                    preferred_employee=preferred,
                )
            )
            task_count += 1

    return {
        "employees": len(scheduler.employees),
        "owners": len(scheduler.owners),
        "pets": sum(len(o.pets) for o in scheduler.owners),
        "tasks": task_count,
    }
