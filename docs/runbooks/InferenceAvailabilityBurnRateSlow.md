# Runbook: InferenceAvailabilityBurnRateSlow

**Alert:** `InferenceAvailabilityBurnRateSlow`
**Severity:** Warning
**SLO:** Availability 99.9% / 7-day rolling window
**Burn rate:** 1.40× over 6 hours (AND confirmed in 30-minute window)

---

## What this alert means

The inference API is returning HTTP 5xx responses at a sustained rate that would exhaust
**5% of the 7-day error budget in 6 hours** if continued. At 10 RPS baseline, this corresponds
to approximately **~302 failed requests in 6 hours** (0.14% of 216,000 requests).

> [!NOTE]
> An earlier draft of this runbook incorrectly stated ~1,080 failed requests.
> The correct figure is 0.14% × 216,000 = **302 failed requests**. Corrected 2026-11-24.

This alert fires when:
```
rate(sentinel_http_requests_total{status_code=~"5.."}[6h])
/ rate(sentinel_http_requests_total[6h])
> 0.00140
AND
rate(sentinel_http_requests_total{status_code=~"5.."}[30m])
/ rate(sentinel_http_requests_total[30m])
> 0.00140
```

This is a **warning** (not critical). The service is degraded but not yet consuming budget
at an emergency rate. Investigate within 30 minutes; escalate if error rate is rising.

---

## Response

1. **Confirm it is not noise:** Check Grafana availability panel over 6-hour view.
   If error rate is flat near the threshold (~0.14%), this may be intermittent degradation.

2. **Follow the same diagnosis steps as [InferenceAvailabilityBurnRateFast.md](InferenceAvailabilityBurnRateFast.md)**
   but with more time for investigation.

3. **Check error rate trend:**
   ```promql
   rate(sentinel_http_requests_total{status_code=~"5.."}[30m])
   / rate(sentinel_http_requests_total[30m])
   ```
   If rising → escalate to critical response.
   If flat or falling → continue monitoring; fix root cause during business hours.

4. **Check whether the fast-burn alert fired in the past 6 hours** (Alertmanager alerts log
   or Grafana alert history). If yes, this is a continuation of a resolved incident — reopen.

---

## Common causes for sustained low-rate errors

- **Flaky downstream dependency:** Postgres connection drops, MLflow registry timeouts
  that happen to coincide with traffic patterns
- **Resource pressure:** Memory or CPU limits being hit intermittently under moderate load
- **Model reload race:** Hot-reload of champion model while requests are in-flight
- **Background cron job interference:** Drift monitor or Airflow job consuming DB connections

---

## Mitigation

Same options as [InferenceAvailabilityBurnRateFast.md](InferenceAvailabilityBurnRateFast.md).
For a slow burn, prefer non-disruptive fixes (connection pool tuning, resource limit adjustment)
over restarts, to avoid introducing brief outages.

---

## References

- [ADR-0021](../adr/0021-slo-definitions-and-burn-rates.md) — SLO arithmetic
- [docs/SLOs.md](../SLOs.md) — full SLO definitions with corrected slow-burn numbers
