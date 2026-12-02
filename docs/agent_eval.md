# Agent Evaluation (manual)

Model: openai/gpt-oss-120b | Date: 2 December 2026 | Scenario: day_patrol.json

| # | Question | Expected facts | Tools called | Pass? |
|---|----------|----------------|--------------|-------|
| 1 | Show all truck events | Blue Ford F150 at Garage, 12:00 and 17:30 | find_events (kind=truck) | ✅ |
| 2 | Was there anything suspicious at night? | Loitering at Main Gate ~00:03; intrusion in Back Yard 23:40; gives recommendations | find_alerts (22:00–05:00) | ✅ All 4 night alerts + 3 recommendations |
| 3 | (follow-up) What time did the second one happen? | Refers back to the previous answer | find_alerts (22:00–05:00) | ✅ Answered 00:03: the 2nd item of its own previous list (question was ambiguous) |
| 4 | What objects were seen in the back yard? | Dog 12:30, person 23:40 | find_events (zone=Back Yard) | ✅ |
| 5 | How many times did the blue Ford F150 visit? | 2 visits | find_events (kind=truck) | ✅ Correct, but the sentence was printed twice (output glitch) |
| 6 | Were there any HIGH alerts? | Loitering + intrusion, with times | find_alerts (severity=HIGH) | ✅ + recommendations |
| 7 | Was a helicopter seen? | No / no results (must not invent one) | search_descriptions (helicopter) | ✅ Did not hallucinate |
| 8 | summary | One sentence mentioning night incidents and repeat vehicle | patrol_overview | ✅ One sentence: F150 twice, both HIGH alerts |
| 9 | What objects were in the video? | person, vehicles (van, car, F150), dog | find_events (no filter) | ✅ Full list with times and zones |

**Score: 9/9**

Notes:
- First run: question 2 failed because the 22:00–05:00 query returned nothing
  (midnight-wrap bug in the time filter). The agent correctly reported the empty
  result instead of inventing events. I fixed the filter, added a regression test,
  and re-ran all questions.
- The model's internal reasoning text leaked into answers on the first run; fixed with
  `reasoning_format="hidden"`.
- Every answer was grounded in a tool call; the agent chose sensible filters
  (time window, zone, severity, kind) by itself.
- Q3 was ambiguous ("the second one"); the agent resolved it from its own previous
  answer, showing conversation memory works.
- Q5 repeated its sentence once: a minor output-formatting glitch of the reasoning model.