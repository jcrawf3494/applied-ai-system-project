from pawpal_system import Activity, Pet, Owner, Scheduler

# --- Setup ---
owner = Owner(
    name="Maria Santos",
    contact_info="maria@email.com",
    payment_info="Visa ending 4242",
)

pet1 = Pet(name="Biscuit", breed="Beagle")
pet2 = Pet(name="Luna", breed="Husky", allergies=["chicken"])

owner.link_owner_to_pet(pet1)
owner.link_owner_to_pet(pet2)

# --- Tasks ---
task1 = Activity(
    type="walk",
    description="Morning walk around the block",
    date="2026-07-02",
    time="08:00",
    frequency="daily",
    pet_name="Biscuit",
)

task2 = Activity(
    type="feeding",
    description="Lunch feeding — no chicken",
    date="2026-07-02",
    time="12:00",
    frequency="daily",
    pet_name="Luna",
)

task3 = Activity(
    type="walk",
    description="Afternoon walk at the park",
    date="2026-07-02",
    time="15:30",
    frequency="daily",
    pet_name="Luna",
)

task4 = Activity(
    type="pickup",
    description="Evening pickup from daycare",
    date="2026-07-02",
    time="17:00",
    frequency="one-time",
    pet_name="Biscuit",
)

pet1.add_activity(task1)
pet1.add_activity(task4)
pet2.add_activity(task2)
pet2.add_activity(task3)

# --- Scheduler ---
scheduler = Scheduler()
scheduler.add_owner(owner)

# --- Print Today's Schedule ---
print("=" * 40)
print("       PAWPAL+ — TODAY'S SCHEDULE")
print("=" * 40)

schedule = scheduler.get_daily_schedule("2026-07-02")

if not schedule:
    print("No tasks scheduled for today.")
else:
    for task in schedule:
        status = "✓" if task.is_complete else "○"
        print(f"[{status}] {task.time}  |  {task.pet_name:<10}  |  {task.description}")

print("=" * 40)
print(f"Total tasks: {len(schedule)}  |  Incomplete: {len(scheduler.get_incomplete_tasks())}")
