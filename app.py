"""PawPal+ Streamlit UI.

Interactive front-end for the scheduling logic in pawpal_system.py. Streamlit
re-runs this whole script top-to-bottom on every interaction, so persistent
data (the owner, the scheduler, the queued task list) lives in
``st.session_state`` rather than in module-level variables.

Page layout
-----------
1.  Owner setup ....... create/update the owner.
2.  Add a pet ......... register pets (with allergies) under the owner.
2b. Add a caretaker ... register caretakers for later task assignment.
3.  Add tasks & optimize .. build an untimed task list, then let the optimizer
    assign start times by priority and explain each placement.
4.  Today's schedule .. the optimized day, with mark-complete / change-time
    controls, conflict + allergy warnings, and caretaker assignment.

The add-owner / add-pet / add-caretaker inputs use ``st.form`` with
``clear_on_submit=True`` so the boxes empty out after each submission.
"""
from datetime import datetime, time
import streamlit as st
from pawpal_system import Owner, Pet, Activity, Scheduler, Caretaker

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")

st.title("🐾 PawPal+")

st.markdown(
    """
Welcome to the PawPal+ starter app.

This file is intentionally thin. It gives you a working Streamlit app so you can start quickly,
but **it does not implement the project logic**. Your job is to design the system and build it.

Use this app as your interactive demo once your backend classes/functions exist.
"""
)

with st.expander("Scenario", expanded=True):
    st.markdown(
        """
**PawPal+** is a pet care planning assistant. It helps a pet owner plan care tasks
for their pet(s) based on constraints like time, priority, and preferences.

You will design and implement the scheduling logic and connect it to this Streamlit UI.
"""
    )

with st.expander("What you need to build", expanded=True):
    st.markdown(
        """
At minimum, your system should:
- Represent pet care tasks (what needs to happen, how long it takes, priority)
- Represent the pet and the owner (basic info and preferences)
- Build a plan/schedule for a day that chooses and orders tasks based on constraints
- Explain the plan (why each task was chosen and when it happens)
"""
    )

st.divider()

# --- Session State Initialization ---
# Streamlit keeps session_state (and the objects stored in it) alive across
# hot-reloads. When the backend classes change shape, those cached instances go
# stale and lack the new methods/fields. Bumping this version forces a clean
# rebuild so the app always matches the current pawpal_system definitions.
APP_STATE_VERSION = 4

if st.session_state.get("state_version") != APP_STATE_VERSION:
    st.session_state.owner = None
    st.session_state.scheduler = Scheduler()
    st.session_state.task_list = []      # tasks the user is queueing up (no times yet)
    st.session_state.plan_display = None  # last optimized plan, for display
    st.session_state.state_version = APP_STATE_VERSION

# Shared handles used by every section below.
scheduler = st.session_state.scheduler
TASK_TYPES = ["walk", "feeding", "pickup", "grooming", "vet", "other"]

# The optimizer needs to know how long each task takes to lay out the day.
# The user doesn't enter this — we use a sensible default per task type.
DEFAULT_DURATIONS = {
    "walk": 30,
    "feeding": 15,
    "pickup": 15,
    "grooming": 45,
    "vet": 60,
    "other": 30,
}

# --- Section 1: Owner Setup ---
st.subheader("1. Owner Setup")

# Wrapped in a form with clear_on_submit=True so the boxes empty after saving.
with st.form("owner_form", clear_on_submit=True):
    owner_name = st.text_input("Owner name", placeholder="e.g. Jordan")
    contact_info = st.text_input("Contact info", placeholder="e.g. jordan@email.com")
    owner_submitted = st.form_submit_button("Save Owner")

if owner_submitted:
    if not owner_name.strip():
        st.warning("Please enter an owner name.")
    else:
        if st.session_state.owner is None:
            new_owner = Owner(name=owner_name, contact_info=contact_info, payment_info="")
            st.session_state.owner = new_owner
            st.session_state.scheduler.add_owner(new_owner)
        else:
            st.session_state.owner.name = owner_name
            st.session_state.owner.contact_info = contact_info
        st.success(f"Owner '{st.session_state.owner.name}' saved.")

if st.session_state.owner:
    o = st.session_state.owner
    st.info(f"Active owner: **{o.name}** | Contact: {o.contact_info}")

st.divider()

# --- Section 2: Add a Pet ---
st.subheader("2. Add a Pet")

if st.session_state.owner is None:
    st.warning("Save an owner first before adding pets.")
else:
    # Form clears the boxes after a pet is added.
    with st.form("pet_form", clear_on_submit=True):
        pet_name = st.text_input("Pet name", placeholder="e.g. Mochi")
        breed = st.text_input("Breed", placeholder="e.g. Shiba Inu")
        allergies_input = st.text_input("Allergies (comma-separated)", placeholder="e.g. chicken, beef")
        pet_submitted = st.form_submit_button("Add Pet")

    if pet_submitted:
        if not pet_name.strip():
            st.warning("Please enter a pet name.")
        else:
            allergies = [a.strip() for a in allergies_input.split(",") if a.strip()]
            new_pet = Pet(name=pet_name, breed=breed, allergies=allergies)
            st.session_state.owner.add_additional_pet(new_pet)
            st.success(f"Added '{new_pet.name}' ({new_pet.breed}) to {st.session_state.owner.name}.")

    if st.session_state.owner.pets:
        pet_list = [f"{p.name} ({p.breed})" for p in st.session_state.owner.pets]
        st.info(f"Pets on file: {', '.join(pet_list)}")

st.divider()

# --- Section 2b: Caretakers (used for task assignment in Section 4) ---
st.subheader("2b. Add a Caretaker")

# Form clears the boxes after a caretaker is added.
with st.form("caretaker_form", clear_on_submit=True):
    caretaker_name = st.text_input("Caretaker name", placeholder="e.g. Alex")
    caretaker_contact = st.text_input("Caretaker contact", placeholder="e.g. alex@email.com")
    caretaker_available = st.checkbox("Available", value=True)
    caretaker_submitted = st.form_submit_button("Add Caretaker")

if caretaker_submitted:
    if not caretaker_name.strip():
        st.warning("Please enter a caretaker name.")
    else:
        new_caretaker = Caretaker(
            name=caretaker_name,
            contact_info=caretaker_contact,
            availability=caretaker_available,
        )
        st.session_state.scheduler.add_caretaker(new_caretaker)
        st.success(f"Caretaker '{new_caretaker.name}' added.")

if st.session_state.scheduler.caretakers:
    names = [
        f"{c.name} ({'available' if c.availability else 'unavailable'})"
        for c in st.session_state.scheduler.caretakers
    ]
    st.info(f"Caretakers on file: {', '.join(names)}")

st.divider()

# --- Section 3: Add Tasks & Optimize the Schedule ---
st.subheader("3. Add Tasks & Optimize the Schedule")
st.caption(
    "Add everything that needs to happen for the animal today — just the task "
    "and how important it is. When you're done, press **Optimize Schedule** and "
    "PawPal+ assigns the times for you, fitting them into the day by priority."
)

# The working day + start time are chosen here and reused by Section 4.
col_d, col_t = st.columns(2)
with col_d:
    work_date = st.date_input("Schedule for date", key="work_date")
with col_t:
    day_start = st.time_input("Day starts at", value=time(8, 0), key="day_start")
work_date_str = str(work_date)

if not st.session_state.owner or not st.session_state.owner.pets:
    st.warning("Add an owner (Section 1) and at least one pet (Section 2) first.")
else:
    pet_options = [p.name for p in st.session_state.owner.pets]

    # --- Add a task to the list (no time — the optimizer decides that) ---
    st.markdown("**Add a task to the list:**")
    c1, c2, c3 = st.columns([2, 3, 2])
    with c1:
        task_pet = st.selectbox("Pet", pet_options, key="task_pet")
    with c2:
        task_desc = st.text_input("Task description", value="Morning walk", key="task_desc")
    with c3:
        task_type = st.selectbox("Task type", TASK_TYPES, key="task_type")
    task_priority = st.slider("Priority (1 = highest, 5 = lowest)", 1, 5, 3, key="task_priority")

    if st.button("➕ Add Task"):
        st.session_state.task_list.append({
            "pet": task_pet,
            "type": task_type,
            "desc": task_desc,
            "priority": int(task_priority),
        })
        st.rerun()

    # --- Show the running list of tasks (still untimed) ---
    if st.session_state.task_list:
        st.markdown("**Tasks to schedule:**")
        for idx, item in enumerate(st.session_state.task_list):
            row, remove = st.columns([6, 1])
            with row:
                st.markdown(
                    f"{idx + 1}. **{item['desc']}** — {item['pet']} · "
                    f"{item['type']} · Priority {item['priority']}"
                )
            with remove:
                if st.button("Remove", key=f"remove_{idx}"):
                    st.session_state.task_list.pop(idx)
                    st.rerun()

        if st.button("🗑️ Clear all tasks"):
            st.session_state.task_list = []
            st.session_state.plan_display = None
            st.rerun()
    else:
        st.info("No tasks added yet. Add some above.")

    # --- Optimize: assign times by priority, then explain the plan ---
    if st.button("🧠 Optimize Schedule"):
        if not st.session_state.task_list:
            st.warning("Add at least one task first.")
        else:
            # Rebuild this day from scratch so re-optimizing never duplicates tasks.
            for pet in st.session_state.owner.pets:
                pet.activities = [a for a in pet.activities if a.date != work_date_str]

            # Turn each listed task into an Activity, all starting at the day's
            # start time; the optimizer then packs them by priority.
            start_str = day_start.strftime("%H:%M")
            for item in st.session_state.task_list:
                pet = next(p for p in st.session_state.owner.pets if p.name == item["pet"])
                pet.add_activity(
                    Activity(
                        type=item["type"],
                        description=item["desc"],
                        date=work_date_str,
                        time=start_str,
                        duration_minutes=DEFAULT_DURATIONS.get(item["type"], 30),
                        priority=item["priority"],
                        pet_name=item["pet"],
                    )
                )

            # Ideas 2, 3, 4: greedy priority planner assigns + commits the times,
            # and gives a reason for each placement.
            entries = scheduler.build_plan(work_date_str, apply=True)
            st.session_state.plan_display = {
                "date": work_date_str,
                "rows": [{
                    "Time": f"{e.scheduled_time}–{e.activity.end_time()}",
                    "Pet": e.activity.pet_name,
                    "Task": e.activity.description,
                    "Priority": e.activity.priority,
                } for e in entries],
                "reasons": [
                    f"**{e.scheduled_time}** — {e.activity.pet_name} · {e.activity.description}: {e.reason}"
                    for e in entries
                ],
            }
            for warning in scheduler.check_allergy_conflicts(work_date_str):
                st.warning(warning)
            st.success("Schedule optimized! Times assigned by priority — see below and in Section 4.")

    # Persist the last optimized plan so its explanation stays visible.
    plan_display = st.session_state.get("plan_display")
    if plan_display and plan_display["date"] == work_date_str:
        st.markdown("**Optimized schedule (times assigned by priority):**")
        st.table(plan_display["rows"])
        st.markdown("**Why this schedule (explanation):**")
        for line in plan_display["reasons"]:
            st.markdown(f"- {line}")

st.divider()

# --- Section 4: Today's Schedule ---
st.subheader("4. Today's Schedule")
st.caption(f"The optimized schedule for {work_date_str}, sorted by time.")

# The Scheduler returns the day's tasks sorted by time.
day_tasks = scheduler.get_daily_schedule(work_date_str)

if not day_tasks:
    st.info(f"No schedule for {work_date_str} yet. Add tasks and optimize in Section 3.")
else:
    st.success(f"{len(day_tasks)} task(s) on {work_date_str}")

    # Surface problems before listing the tasks:
    #   - overlapping time intervals (duration-aware conflict detection)
    for warning in scheduler.detect_conflicts(work_date_str):
        st.warning(warning)
    #   - feedings that clash with a pet's listed allergies
    for warning in scheduler.check_allergy_conflicts(work_date_str):
        st.warning(warning)

    # Render each task as a row with its time interval, priority, pet, and
    # caretaker (if assigned), followed by inline edit controls.
    for i, t in enumerate(day_tasks):
        status = "✅ Done" if t.is_complete else "🕓 Pending"
        who = f" · {t.caretaker_name}" if t.caretaker_name else ""
        st.markdown(
            f"**{t.time}–{t.end_time()}** | P{t.priority} | "
            f"{t.pet_name} | {t.description}{who} | _{status}_"
        )

        col_a, col_b, col_c = st.columns([1, 1, 1])

        # Column A — mark the task done. For a 'daily'/'weekly' task this also
        # spawns the next occurrence; one-time tasks (the default here) just
        # flip to complete.
        with col_a:
            if not t.is_complete:
                if st.button("Mark Complete", key=f"complete_{i}"):
                    next_task = scheduler.mark_task_complete(t)
                    if next_task is not None:
                        st.success(
                            f"Completed. Next {t.frequency} occurrence created "
                            f"for {next_task.date}."
                        )
                    else:
                        st.success("Task marked complete.")
                    st.rerun()
            else:
                st.caption("Completed")

        # Columns B & C — manually override the optimizer's time for this task.
        # The picker (B) is pre-filled with the task's current time; the button
        # (C) commits the change. Note: re-optimizing in Section 3 regenerates
        # the day and would overwrite manual edits made here.
        with col_b:
            new_time = st.time_input(
                "New time",
                value=datetime.strptime(t.time, "%H:%M").time(),
                key=f"time_{i}",
                label_visibility="collapsed",
            )
        with col_c:
            if st.button("Update Time", key=f"update_{i}"):
                scheduler.change_task_time(t, new_time.strftime("%H:%M"))
                st.success(f"Time updated to {new_time.strftime('%H:%M')}.")
                st.rerun()

    # Distribute the day's tasks to available caretakers, round-robin. Writes
    # the caretaker's name onto each task (shown inline above after a rerun).
    if st.button("Assign Caretakers"):
        if not scheduler.caretakers:
            st.warning("Add at least one caretaker in Section 2b first.")
        else:
            assignments = scheduler.assign_caretakers(work_date_str)
            st.write("**Caretaker assignments:**")
            for task, caretaker_assigned in assignments:
                label = caretaker_assigned if caretaker_assigned else "⚠️ no available caretaker"
                st.markdown(f"- **{task.time}** {task.description} → {label}")
