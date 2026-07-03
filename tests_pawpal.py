import pytest
from pawpal_system import Activity, Pet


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
