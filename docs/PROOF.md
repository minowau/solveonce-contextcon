# Proof pakka — Challenge 2 (measured run)

Memory source: **meko** · dataset: synthetic: 30 core tickets (10 first-time, 20 repeats) + 6 multilingual repeats + human-escalation pair + 12 grouping tickets

## First-time vs repeat (the Challenge-2 comparison)

| Metric | First-time (10) | Repeat (20) | Improvement |
|---|---:|---:|---:|
| Avg latency (measured) | 7585 ms | 4718 ms | 37.8% faster |
| Avg est. tokens (model) | 2400 | 120 | 95.0% cheaper |
| Avg agent steps (model) | 6.0 | 1.0 | 83.3% fewer |
| Est. resolution minutes (model) | 450 total | 100 total | repeats ~5 min vs ~45 min fresh |

20/20 repeats reused a **human-approved** fix; an unapproved proposal was
probed and correctly **not** reused. Every ticket searched Meko memory +
knowledge base **before** solving (decision-trace order asserted).

## Multilingual shared memory
- INC-ML1 [hi] reused=True key=db-pool-exhaustion
- INC-ML2 [es] reused=True key=db-pool-exhaustion
- INC-ML3 [fr] reused=True key=db-pool-exhaustion
- INC-ML4 [de] reused=True key=db-pool-exhaustion
- INC-ML5 [pt] reused=True key=db-pool-exhaustion
- INC-ML6 [hi] reused=True key=disk-full

## Human escalation learns
Unknown ticket → Tier-3 human with specialist packet → human fix remembered
+ promoted → repeat reused at Tier-1: **True**.

## Known-issue grouping
12 tickets → 7 known issues, 5 duplicates linked.

## Checks
- ✅ 30 tickets handled (10 first + 20 repeats) first=10 repeats=20
- ✅ only human-approved fixes remembered (pending probe not reused) 
- ✅ 20/20 repeats reused 
- ✅ search memory+KB before solving on every ticket 
- ✅ repeats routed Tier-1 
- ✅ multilingual repeats reuse shared memory (>=5/6) [('hi', True, 'db-pool-exhaustion'), ('es', True, 'db-pool-exhaustion'), ('fr', True, 'db-pool-exhaustion'), ('de', True, 'db-pool-exhaustion'), ('pt', True, 'db-pool-exhaustion'), ('hi', True, 'disk-full')]
- ✅ customer replies in ticket language 
- ✅ unknown escalates to human with specialist packet 
- ✅ human escalation fix remembered + promoted 
- ✅ repeat of human-fixed issue reuses at Tier-1 human-a57165ce4297
- ✅ grouping links duplicates (12 tickets -> <=8 known issues) issues=7 dup=5
- ✅ copilot brief complete 

> Reuse/routing/latency measured in this run. Tokens, steps and resolution minutes are a labelled synthetic model (fresh 2400 tok/6 steps/~45min; reuse 120-350 tok/1-2 steps/~5min), not measured LLM usage. Dataset is synthetic.
