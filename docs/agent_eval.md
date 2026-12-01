# Agent Evaluation (manual)

Model: <GROQ_MODEL> | Date: <date> | Scenario: day_patrol.json

| # | Question | Expected facts | Tools called | Pass? |
|---|----------|----------------|--------------|-------|
| 1 | Show all truck events | Blue Ford F150 at Garage, 12:00 and 17:30 | | |
| 2 | Was there anything suspicious at night? | Loitering at Main Gate ~00:03; intrusion in Back Yard 23:40; gives recommendations | | |
| 3 | (follow-up) What time did the second one happen? | 23:40 (uses conversation memory) | | |
| 4 | What objects were seen in the back yard? | Dog 12:30, person 23:40 | | |
| 5 | How many times did the blue Ford F150 visit? | 2 visits | | |
| 6 | Were there any HIGH alerts? | Loitering + intrusion, with times | | |
| 7 | Was a helicopter seen? | No / no results (must not invent one) | | |
| 8 | summary | One sentence mentioning night incidents and repeat vehicle | | |
| 9 | What objects were in the video? (bonus example from the brief) | person, vehicles (van, car, F150), dog | | |