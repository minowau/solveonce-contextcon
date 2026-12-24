# Per-incident benchmark results

Synthetic 30 incidents against real local Meko. Token/step figures use the labelled synthetic cost model; reuse, score and latency are measured.

| ID | Key | Reused | Score | Steps | Est. tokens | Latency ms | Source |
|---|---|---:|---:|---:|---:|---:|---|
| INC-001 | db-pool-exhaustion | no | 0.000 | 6 | 2400 | 863 | meko |
| INC-002 | oom-leak | no | 0.317 | 6 | 2400 | 209 | meko |
| INC-003 | tls-expiry | no | 0.196 | 6 | 2400 | 190 | meko |
| INC-004 | dns-stale | no | 0.231 | 6 | 2400 | 193 | meko |
| INC-005 | disk-full | no | 0.226 | 6 | 2400 | 193 | meko |
| INC-006 | auth-token | no | 0.177 | 6 | 2400 | 204 | meko |
| INC-007 | slow-query | no | 0.180 | 6 | 2400 | 192 | meko |
| INC-008 | queue-backlog | no | 0.237 | 6 | 2400 | 124 | meko |
| INC-009 | bad-deploy | no | 0.314 | 6 | 2400 | 177 | meko |
| INC-010 | rate-limit | no | 0.247 | 6 | 2400 | 305 | meko |
| INC-011 | db-pool-exhaustion | yes | 0.767 | 2 | 350 | 36 | meko |
| INC-012 | oom-leak | yes | 0.736 | 2 | 350 | 93 | meko |
| INC-013 | tls-expiry | yes | 0.796 | 2 | 350 | 167 | meko |
| INC-014 | dns-stale | yes | 0.789 | 2 | 350 | 102 | meko |
| INC-015 | disk-full | yes | 0.736 | 2 | 350 | 95 | meko |
| INC-016 | auth-token | yes | 0.713 | 2 | 350 | 23 | meko |
| INC-017 | slow-query | yes | 0.806 | 2 | 350 | 86 | meko |
| INC-018 | queue-backlog | yes | 0.798 | 2 | 350 | 91 | meko |
| INC-019 | bad-deploy | yes | 0.659 | 2 | 350 | 32 | meko |
| INC-020 | rate-limit | yes | 0.725 | 2 | 350 | 93 | meko |
| INC-021 | db-pool-exhaustion | yes | 0.715 | 2 | 350 | 86 | meko |
| INC-022 | oom-leak | yes | 0.850 | 2 | 350 | 25 | meko |
| INC-023 | tls-expiry | yes | 0.705 | 2 | 350 | 94 | meko |
| INC-024 | dns-stale | yes | 0.813 | 2 | 350 | 92 | meko |
| INC-025 | disk-full | yes | 0.762 | 2 | 350 | 94 | meko |
| INC-026 | auth-token | yes | 0.747 | 2 | 350 | 91 | meko |
| INC-027 | slow-query | yes | 0.742 | 2 | 350 | 99 | meko |
| INC-028 | queue-backlog | yes | 0.772 | 2 | 350 | 27 | meko |
| INC-029 | bad-deploy | yes | 0.828 | 2 | 350 | 98 | meko |
| INC-030 | rate-limit | yes | 0.734 | 2 | 350 | 170 | meko |

Totals: 10 fresh, 20 reused (66.7%), est. tokens 72,000 → 31,000 (−56.9%), steps 180 → 100, avg latency 145 ms.
