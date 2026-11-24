# Runbook: InferenceLatencyP95BurnRateSlow

**Alert:** `InferenceLatencyP95BurnRateSlow`
**Severity:** Warning
**SLO:** Latency — 95% of requests complete in < 100 ms / 7-day rolling window
**Trigger:** > 7.0% of requests exceed 100 ms in 6 hours (AND confirmed in 30 min)

---

## What this alert means

More than 7.0% of `POST /v1/predict` requests are taking longer than 100 ms, sustained
over a 6-hour window and confirmed over 30 minutes:

```promql
(1 - (
  sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[6h]))
  / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[6h]))
)) > 0.070
AND
(1 - (
  sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[30m]))
  / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[30m]))
)) > 0.070
```

7.0% = 1.40 × the latency budget rate (5% of requests slow).

This is a **warning** (not critical). Latency is elevated but the budget is not being
consumed at an emergency rate. Investigate and fix within the next business day.

---

## Response

1. **Confirm sustained degradation:** Check Grafana → Latency panel over 6-hour window.
   If the slow fraction is fluctuating around 7%, this may be noisy data at low traffic.

2. **Check 30-minute trend:**
   ```promql
   1 - (
     sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[30m]))
     / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[30m]))
   )
   ```
   If rising → escalate to critical investigation.

3. **Follow diagnosis steps from [InferenceLatencyP95BurnRateFast.md](InferenceLatencyP95BurnRateFast.md).**

---

## Common causes for sustained slow-burn latency degradation

- **Resource pressure under moderate load:** CPU limits being hit at business-hours traffic peaks
- **Background logging queue saturation:** High durability throughput competing with request path
- **Gradual memory pressure:** GC pressure if any in-process Python components grow over time
- **New model is slower:** A recently promoted challenger model may have more trees than champion

---

## References

- [ADR-0021](../adr/0021-slo-definitions-and-burn-rates.md) — latency SLI bucket-ratio decision
- [docs/SLOs.md](../SLOs.md) — full latency SLO arithmetic
