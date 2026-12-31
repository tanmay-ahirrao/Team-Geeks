# Judge Q&A: honest answers

Update these after integration. Anything marked (PRD) comes from the PRD and was not re-checked here.

## Honest limits
- The demo uses stand-in agents, a scripted model and synthetic data.
- No live model run had happened in this project when the PRD was written (PRD 1.3). Check `docs/agents/model_report.json` before the day.
- Marathi/Hindi quality and JSON reliability are unmeasured.
- A post-triage safety check cannot unsend a message already delivered (PRD).

## Twenty questions
1. **What makes this agentic?** The design needs all five: event-triggered, model-decided, guarded, explainable, degradable. The demo stand-ins illustrate the guard and the record; they do not prove the five.
2. **Is that a live model?** No. It is scripted. There is a switch for a live one.
3. **How accurate is it?** We have no live accuracy figure. Scripted tests check behaviour, not accuracy.
4. **Can an agent close a case?** No such tool exists in the design.
5. **What needs a human?** Reroute, lowering priority, SLA extension, duplicate close, reopen and group messages go to approval.
6. **What if the model is down?** The design falls back to v21 behaviour. Our harness tests agents with the model off; the full system needs the integration run.
7. **Sensitive complaints?** The agent gets no text, does not act outward, and the citizen sees only fixed templates.
8. **Prompt injection?** Complaint text is data, tools are allow-listed, arguments validated. This limits what an injection can do; it does not stop a model being fooled.
9. **Can it invent a promise to a citizen?** Templates first, then a checker for numbers and promise words. The checker can miss wording it does not know.
10. **Is the sensitivity detection perfect?** No. A missed sensitive case would be treated as ordinary; that is why the other guards and human review exist.
11. **Did the Verifier analyse that photo?** No. The demo uses a seeded locality.
12. **Is the root cause proven?** No. It is a hypothesis for an officer.
13. **Where do the statistics come from?** Computed from the seeded rows. They say nothing about real talukas.
14. **Is this real Nanded data?** No. Real taluka names, invented complaints.
15. **What does it cost?** The design adds no new paid service; model use is through the Sarvam API (PRD), whose limits we must check.
16. **How is it audited?** Each action gets an audit row and each run a record (design, Track A).
17. **How is it tested?** Trajectories, random hostile answers and an invariant pack. The test cases are written by us, so they are not independent.
18. **Privacy?** No complaint text in spans, logs or summaries is a rule; our harness checks summaries, spans and instructions with a marker string, not logs.
19. **Will it scale to a district?** Not load-tested. The queue is in the existing database.
20. **What would you do next?** Live measurement, a 24-hour soak, language review, then a pilot with approvals on.
