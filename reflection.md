# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

- Briefly describe your initial UML design.
            ACTIONS NEEDED: 
            -Add a pet
            -Schedule a walk
            -Schedule a pick up
            -See pet details
            -See owner details
            -Add owner
            -Add notes on pet
            -See daily schedule
            -See tasks for pet 

- What classes did you include, and what responsibilities did you assign to each?
Objects needed: 
Pet
    Attributes
            name
            breed
            allergies
    Methods
        add pet
        add activity 
        add notes
        add name 
        update information
Owner
    Attributes
        name
        pet name
        contact info
        payment information
    Methods
        Add owner
        link owner to pet 
        add additional pets
        contact owner
        take payment 
Caretaker
    Attributes
        name
        assigned pets. 
        schedule 
        contact information 
        availability 
    Methods
        add assignment 
        add schedule 
        modify schedule 
        contact
        add assigned pet




**b. Design changes**

- Did your design change during implementation?
- If yes, describe at least one change and why you made it.
Based on the prompt for the AI to check the skeleton it made it offered these suggestions as changes. 
Location	Change
Activity	Add pet_name: str and caretaker_name: str fields
Pet	Add owner: Optional[Owner] = None
Caretaker	Change schedule to schedules: List[Schedule]
Activity	Move schedule_walk/schedule_pickup to Caretaker or Schedule

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

- What constraints does your scheduler consider (for example: time, priority, preferences)?
I put it on priority first and then on time. With the tasks with a higher priority being put first in the schedule optimizer. 

- How did you decide which constraints mattered most?
I decided this because it was the most practical. 

**b. Tradeoffs**

- Describe one tradeoff your scheduler makes.
The schedule trades off the priority for the amount of time in the day and what all is needed to be done.
- Why is that tradeoff reasonable for this scenario?
This is reasonable because there is a limited amount of time in the day and some things like getting food and going the vet are more important than going on a normal walk. But still important is the walk. So the optimzer does the best to make sure as much is included as possible in the day. 

---

## 3. AI Collaboration

**a. How you used AI**

- How did you use AI tools during this project (for example: design brainstorming, debugging, refactoring)?
I used it for every step. I used it more as a tool to help expand my planning and then implement those plans
- What kinds of prompts or questions were most helpful?
Plans that told the AI to plan and then show me what I could to do test and then allowed me to give feedback. 

**b. Judgment and verification**

- Describe one moment where you did not accept an AI suggestion as-is.
There were a few times. When I was changing the lay out that it made some changes that were not optimal in the performance or the idea that I had in mind. 
- How did you evaluate or verify what the AI suggested?
I tested it. By refreshing the app and by reading the code. 

---

## 4. Testing and Verification

**a. What you tested**

- What behaviors did you test?
Conflicts, duplicates, priority mismatch. 
- Why were these tests important?
Because they could cause the system to break if not completed to standard. 

**b. Confidence**

- How confident are you that your scheduler works correctly?
90% Confident. 
- What edge cases would you test next if you had more time?
What happens if all events in the day are the highest level of priority? 

---

## 5. Reflection

**a. What went well**

- What part of this project are you most satisfied with?

I really like how it turned out overall. I think after some prompt changing and different iterations the app turned out well. .

**b. What you would improve**

- If you had another iteration, what would you improve or redesign?
I think I would try to do better at the initial planning and be more proactive at telling what the AI to do and to plan. I feel like there I had to take a few steps back to clarify things from the planning stage that if I had spent time initially it would have not been an issue. 

**c. Key takeaway**

- What is one important thing you learned about designing systems or working with AI on this project?
Be specific with what you ask and context is key. There is a difference between write this code and using python and best python practices write methods for this code. Things like that. 