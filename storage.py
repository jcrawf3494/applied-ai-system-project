"""On-disk persistence for PawPal+ — a lightweight JSON "database".

Streamlit keeps the live :class:`Scheduler` in ``st.session_state``, which is
wiped every time the server restarts. This module lets the app snapshot that
Scheduler to a JSON file and reload it on startup, so clients, pets, staff, and
booked tasks survive across sessions.

The whole domain graph is flattened to plain dicts/lists and written with the
standard-library ``json`` module — no external database or dependency. The two
tricky bits are handled explicitly:

- ``Pet.owner`` is a back-reference to its Owner, which would make a naive
  serializer loop forever. We never store it; on load we rebuild the link via
  ``Owner.link_owner_to_pet``.
- ``Employee.assignments`` holds the same Activity objects that already live on
  each pet. We don't store them twice; on load we re-attach each activity to its
  employee by matching ``activity.caretaker_name``.

Public API
----------
    save_app_state(scheduler, request_queue, last_build[, path])
                                        # write a full snapshot (data + UI state)
    load_app_state([path]) -> (Scheduler, request_queue, last_build)
                                        # read one back (clean state if none)
    app_state_to_json(...) -> str       # for "export a backup"
    app_state_from_json(text) -> (Scheduler, request_queue, last_build)
    save_scheduler(scheduler[, path])   # legacy: snapshot without UI state
    load_scheduler([path]) -> Scheduler # legacy: scheduler only
    scheduler_to_json(scheduler) -> str
    scheduler_from_json(text) -> Scheduler
    clear_saved_data([path])            # delete the snapshot file
    DEFAULT_DB_PATH                     # where the snapshot lives by default

Beyond the domain graph, the snapshot also carries the front desk's working
state so nothing is lost between launches:

- ``request_queue`` — intake requests not yet run through the matcher
  (plain dicts already, stored verbatim).
- ``last_build`` — the last matcher result ({"date", "entries"} with
  StaffedEntry objects). Entries are stored with a flattened copy of their
  activity; on load they are rebuilt as display-ready StaffedEntry objects.
"""
from __future__ import annotations

import dataclasses
import json
import os
from typing import List, Optional, Tuple

from pawpal_system import Activity, Employee, Owner, Pet, Scheduler, StaffedEntry

# The snapshot lives next to the code so it's found no matter where the app is
# launched from, and is easy to spot, back up, or delete.
DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "pawpal_data.json")

# Bumped only if the on-disk shape changes in a breaking way; stored in the file
# so a future loader could migrate old snapshots.
# v2 added "request_queue" and "last_build" — the loader tolerates their
# absence, so v1 snapshots still load fine.
SCHEMA_VERSION = 2


# ---------------------------------------------------------------------------
# Serialize:  Scheduler -> plain dict
# ---------------------------------------------------------------------------
def _activity_to_dict(activity: Activity) -> dict:
    """Flatten an Activity to a dict. It holds only primitives, so asdict is safe."""
    return dataclasses.asdict(activity)


def _pet_to_dict(pet: Pet) -> dict:
    """Flatten a Pet, skipping its ``owner`` back-reference (rebuilt on load)."""
    return {
        "name": pet.name,
        "breed": pet.breed,
        "allergies": list(pet.allergies),
        "notes": pet.notes,
        "activities": [_activity_to_dict(a) for a in pet.activities],
    }


def _owner_to_dict(owner: Owner) -> dict:
    """Flatten an Owner and all of its pets."""
    return {
        "name": owner.name,
        "contact_info": owner.contact_info,
        "payment_info": owner.payment_info,
        "pets": [_pet_to_dict(p) for p in owner.pets],
    }


def _employee_to_dict(employee: Employee) -> dict:
    """Flatten an Employee. ``assignments`` are rebuilt on load, so we skip them.

    ``shifts`` maps a weekday to a list of (start, end) tuples; JSON has no
    tuple type, so each window is written as a two-item list.
    """
    return {
        "name": employee.name,
        "role": employee.role,
        "contact_info": employee.contact_info,
        "skills": list(employee.skills),
        "shifts": {
            day: [list(window) for window in windows]
            for day, windows in employee.shifts.items()
        },
    }


def _staffed_entry_to_dict(entry: StaffedEntry) -> dict:
    """Flatten a StaffedEntry (one matcher decision) for the snapshot.

    The entry's activity is stored as a copy — on load it is rebuilt as a
    standalone Activity used purely for display, so it doesn't need to be
    re-linked to a live pet.
    """
    return {
        "activity": _activity_to_dict(entry.activity),
        "employee_name": entry.employee_name,
        "scheduled_time": entry.scheduled_time,
        "original_time": entry.original_time,
        "was_moved": entry.was_moved,
        "preference_honored": entry.preference_honored,
        "reason": entry.reason,
    }


def scheduler_to_dict(scheduler: Scheduler) -> dict:
    """Turn a whole Scheduler into a JSON-ready dict.

    Only owners (with their pets/activities) and employees are stored — that's
    the full state the UI creates. Caretaker assignments are derived data and
    are reconstructed on load, so they aren't written out.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "owners": [_owner_to_dict(o) for o in scheduler.owners],
        "employees": [_employee_to_dict(e) for e in scheduler.employees],
    }


def app_state_to_dict(
    scheduler: Scheduler,
    request_queue: List[dict] = (),
    last_build: Optional[dict] = None,
) -> dict:
    """Full snapshot: the domain graph plus the front desk's working state."""
    data = scheduler_to_dict(scheduler)
    data["request_queue"] = [dict(item) for item in request_queue]
    data["last_build"] = (
        {
            "date": last_build["date"],
            "entries": [_staffed_entry_to_dict(e) for e in last_build["entries"]],
        }
        if last_build
        else None
    )
    return data


# ---------------------------------------------------------------------------
# Deserialize:  plain dict -> Scheduler
# ---------------------------------------------------------------------------
def _only_known_fields(cls, data: dict) -> dict:
    """Keep only keys that are real fields of ``cls``.

    Guards against an older snapshot that has a field the current dataclass no
    longer defines (which would make the constructor raise).
    """
    valid = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in data.items() if k in valid}


def _activity_from_dict(data: dict) -> Activity:
    """Rebuild an Activity, ignoring any stale keys from an older snapshot."""
    return Activity(**_only_known_fields(Activity, data))


def _pet_from_dict(data: dict) -> Pet:
    """Rebuild a Pet and append its activities directly (names already stamped)."""
    pet = Pet(
        name=data["name"],
        breed=data.get("breed", ""),
        allergies=list(data.get("allergies", [])),
        notes=data.get("notes", ""),
    )
    for activity_data in data.get("activities", []):
        pet.activities.append(_activity_from_dict(activity_data))
    return pet


def _owner_from_dict(data: dict) -> Owner:
    """Rebuild an Owner and re-link each pet back to it."""
    owner = Owner(
        name=data["name"],
        contact_info=data.get("contact_info", ""),
        payment_info=data.get("payment_info", ""),
    )
    for pet_data in data.get("pets", []):
        owner.link_owner_to_pet(_pet_from_dict(pet_data))
    return owner


def _employee_from_dict(data: dict) -> Employee:
    """Rebuild an Employee, restoring shift windows as (start, end) tuples."""
    return Employee(
        name=data["name"],
        role=data.get("role", "Pet care specialist"),
        contact_info=data.get("contact_info", ""),
        skills=list(data.get("skills", [])),
        shifts={
            day: [tuple(window) for window in windows]
            for day, windows in data.get("shifts", {}).items()
        },
    )


def _staffed_entry_from_dict(data: dict) -> StaffedEntry:
    """Rebuild a StaffedEntry with a standalone (display-only) Activity."""
    return StaffedEntry(
        activity=_activity_from_dict(data["activity"]),
        employee_name=data.get("employee_name"),
        scheduled_time=data.get("scheduled_time"),
        original_time=data.get("original_time", ""),
        was_moved=data.get("was_moved", False),
        preference_honored=data.get("preference_honored"),
        reason=data.get("reason", ""),
    )


def scheduler_from_dict(data: dict) -> Scheduler:
    """Rebuild a Scheduler from a dict produced by :func:`scheduler_to_dict`."""
    scheduler = Scheduler()
    for owner_data in data.get("owners", []):
        scheduler.owners.append(_owner_from_dict(owner_data))
    for employee_data in data.get("employees", []):
        scheduler.employees.append(_employee_from_dict(employee_data))

    # Re-attach each already-assigned task to its employee, so the "By staffer"
    # view and workload counts are correct without re-running the matcher.
    employees_by_name = {e.name: e for e in scheduler.employees}
    for activity in scheduler.get_all_tasks():
        employee = employees_by_name.get(activity.caretaker_name)
        if employee is not None:
            employee.assignments.append(activity)

    return scheduler


def app_state_from_dict(data: dict) -> Tuple[Scheduler, List[dict], Optional[dict]]:
    """Rebuild the full app state from a dict made by :func:`app_state_to_dict`.

    Tolerates v1 snapshots (no queue / build keys) by returning a clean queue
    and no build result.
    """
    scheduler = scheduler_from_dict(data)
    request_queue = [dict(item) for item in data.get("request_queue", [])]

    build_data = data.get("last_build")
    last_build = None
    if build_data:
        last_build = {
            "date": build_data.get("date", ""),
            "entries": [
                _staffed_entry_from_dict(entry)
                for entry in build_data.get("entries", [])
            ],
        }
    return scheduler, request_queue, last_build


# ---------------------------------------------------------------------------
# File / string I/O
# ---------------------------------------------------------------------------
def app_state_to_json(
    scheduler: Scheduler,
    request_queue: List[dict] = (),
    last_build: Optional[dict] = None,
) -> str:
    """Serialize the full app state to a pretty JSON string (snapshot/export)."""
    return json.dumps(app_state_to_dict(scheduler, request_queue, last_build), indent=2)


def app_state_from_json(text: str) -> Tuple[Scheduler, List[dict], Optional[dict]]:
    """Parse a JSON string (file or upload) back into the full app state."""
    return app_state_from_dict(json.loads(text))


def scheduler_to_json(scheduler: Scheduler) -> str:
    """Serialize a Scheduler to a pretty JSON string (no UI state)."""
    return json.dumps(scheduler_to_dict(scheduler), indent=2)


def scheduler_from_json(text: str) -> Scheduler:
    """Parse a JSON string (from a file or upload) back into a Scheduler."""
    return scheduler_from_dict(json.loads(text))


def save_app_state(
    scheduler: Scheduler,
    request_queue: List[dict] = (),
    last_build: Optional[dict] = None,
    path: str = DEFAULT_DB_PATH,
) -> None:
    """Write a full snapshot (domain data + front-desk state) to ``path``.

    Writes to a temporary file first and then renames it into place, so an
    interrupted write can't leave a half-written, unreadable snapshot behind.
    """
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        handle.write(app_state_to_json(scheduler, request_queue, last_build))
    os.replace(tmp_path, path)


def load_app_state(path: str = DEFAULT_DB_PATH) -> Tuple[Scheduler, List[dict], Optional[dict]]:
    """Load the full app state from ``path``.

    Returns a clean state (empty Scheduler, empty queue, no build) if the file
    doesn't exist yet or can't be read/parsed — a missing or corrupt snapshot
    never crashes the app.
    """
    if not os.path.exists(path):
        return Scheduler(), [], None
    try:
        with open(path, encoding="utf-8") as handle:
            return app_state_from_json(handle.read())
    except (json.JSONDecodeError, OSError, KeyError, TypeError):
        # Corrupt or incompatible snapshot — start clean rather than crash.
        return Scheduler(), [], None


def save_scheduler(scheduler: Scheduler, path: str = DEFAULT_DB_PATH) -> None:
    """Legacy wrapper: snapshot the scheduler with no front-desk state."""
    save_app_state(scheduler, (), None, path)


def load_scheduler(path: str = DEFAULT_DB_PATH) -> Scheduler:
    """Legacy wrapper: load only the Scheduler from a snapshot."""
    return load_app_state(path)[0]


def clear_saved_data(path: str = DEFAULT_DB_PATH) -> None:
    """Delete the snapshot file if it exists (used by 'Clear all data')."""
    if os.path.exists(path):
        os.remove(path)


def snapshot_exists(path: str = DEFAULT_DB_PATH) -> bool:
    """Return True if a saved snapshot file is present."""
    return os.path.exists(path)
