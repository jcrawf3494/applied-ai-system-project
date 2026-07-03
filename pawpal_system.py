from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Activity:
    type: str
    description: str
    date: str
    time: str
    frequency: str = "one-time"
    status: str = "pending"
    is_complete: bool = False
    pet_name: str = ""
    caretaker_name: str = ""

    def mark_complete(self) -> None:
        """Mark this activity as done and update its status string."""
        self.is_complete = True
        self.status = "complete"


@dataclass
class Pet:
    name: str
    breed: str
    allergies: List[str] = field(default_factory=list)
    notes: str = ""
    activities: List[Activity] = field(default_factory=list)
    owner: Optional[Owner] = None

    def add_activity(self, activity: Activity) -> None:
        activity.pet_name = self.name
        self.activities.append(activity)

    def add_notes(self, note: str) -> None:
        self.notes = f"{self.notes}\n{note}".strip()

    def update_info(self, **kwargs) -> None:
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
        print(f"Owner '{self.name}' registered | contact: {self.contact_info}")

    def link_owner_to_pet(self, pet: Pet) -> None:
        pet.owner = self
        if pet not in self.pets:
            self.pets.append(pet)

    def add_additional_pet(self, pet: Pet) -> None:
        pet.owner = self
        if pet not in self.pets:
            self.pets.append(pet)

    def contact_owner(self) -> None:
        print(f"Contacting {self.name} at {self.contact_info}")

    def take_payment(self) -> None:
        print(f"Processing payment for {self.name} via {self.payment_info}")

    def get_all_tasks(self) -> List[Activity]:
        tasks = []
        for pet in self.pets:
            tasks.extend(pet.activities)
        return tasks


@dataclass
class Schedule:
    date: str
    activities: List[Activity] = field(default_factory=list)

    def add_activity(self, activity: Activity) -> None:
        self.activities.append(activity)

    def get_daily_schedule(self) -> List[Activity]:
        return sorted(self.activities, key=lambda a: a.time)

    def get_tasks_for_pet(self, pet: Pet) -> List[Activity]:
        return [a for a in self.activities if a.pet_name == pet.name]


@dataclass
class Caretaker:
    name: str
    contact_info: str
    availability: bool = True
    assigned_pets: List[Pet] = field(default_factory=list)
    schedules: List[Schedule] = field(default_factory=list)

    def add_assignment(self, pet: Pet) -> None:
        if pet not in self.assigned_pets:
            self.assigned_pets.append(pet)

    def add_schedule(self, schedule: Schedule) -> None:
        self.schedules.append(schedule)

    def modify_schedule(self, date: str, old_activity: Activity, new_activity: Activity) -> None:
        for schedule in self.schedules:
            if schedule.date == date and old_activity in schedule.activities:
                idx = schedule.activities.index(old_activity)
                schedule.activities[idx] = new_activity
                return

    def contact(self) -> None:
        print(f"Contacting {self.name} at {self.contact_info}")

    def schedule_walk(self, pet: Pet, date: str, time: str) -> None:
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
        for schedule in self.schedules:
            if schedule.date == date:
                return schedule
        new_schedule = Schedule(date=date)
        self.schedules.append(new_schedule)
        return new_schedule


@dataclass
class Scheduler:
    owners: List[Owner] = field(default_factory=list)

    def add_owner(self, owner: Owner) -> None:
        if owner not in self.owners:
            self.owners.append(owner)

    def get_all_tasks(self) -> List[Activity]:
        tasks = []
        for owner in self.owners:
            tasks.extend(owner.get_all_tasks())
        return tasks

    def get_tasks_by_date(self, date: str) -> List[Activity]:
        return [t for t in self.get_all_tasks() if t.date == date]

    def get_tasks_by_pet(self, pet_name: str) -> List[Activity]:
        return [t for t in self.get_all_tasks() if t.pet_name == pet_name]

    def get_incomplete_tasks(self) -> List[Activity]:
        return [t for t in self.get_all_tasks() if not t.is_complete]

    def mark_task_complete(self, activity: Activity) -> None:
        activity.mark_complete()

    def add_task(self, pet: Pet, activity: Activity) -> None:
        pet.add_activity(activity)

    def get_daily_schedule(self, date: str) -> List[Activity]:
        return sorted(self.get_tasks_by_date(date), key=lambda t: t.time)
