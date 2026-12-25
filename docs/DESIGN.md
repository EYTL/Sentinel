# Sentinel: design decisions and known limits

This page answers the three questions an interviewer is most likely to ask about Sentinel, with the
evidence behind each answer: the code, the tests and real runs. The short versions are in the
README under [Design decisions](../README.md#design-decisions).

| Question | Short answer | Proof |
|---|---|---|
| Why 3 failures? | One failed check is often a blip. Three in a row is an outage. | `tests/test_logic.py` (threshold, blips), the demo run in the README |
| Why a cooldown? | So a service that a restart can't fix isn't restarted in a loop. | `tests/test_healing.py`, `tests/test_limits.py`, the run below |
| What can't it fix? | Anything a restart doesn't cure, plus a few gaps in Sentinel itself. | `tests/test_limits.py`, the run below |

## 1. Why 3 failures in a row?

The failure counter (`update_failures` in `sentinel/main.py`) goes up by one on every failed check and
back to 0 on any good one. Sentinel acts only when it reaches `failure_threshold` (3 by default).

- **It avoids restarting a healthy service.** A single slow response or network hiccup is common.
  If such a blip happened on 1% of checks, and blips were independent, a false restart would need
  three in a row: about one in a million checks, instead of one in a hundred.
- **It still reacts fast.** With a 10-second interval, the third failure comes 20 seconds after the
  first. In the README demo, a stopped container was back and the incident closed 30 seconds after
  the first failed check.
- **It's a setting, not a magic number.** `SENTINEL_FAILURE_THRESHOLD` and
  `SENTINEL_INTERVAL_SECONDS` together set the trade-off. Time to react is roughly
  `(threshold - 1) × interval`. A payment API might use a 5-second interval; a nightly batch job could
  wait much longer.
- **Proof:** `test_no_restart_at_one_or_two_failures_restart_at_three`,
  `test_threshold_comes_from_the_config` and `test_scattered_blips_never_reach_the_threshold`
  (DOWN, DOWN, UP, DOWN, DOWN, UP, DOWN never causes a restart).

## 2. Why a cooldown?

`try_restart` in `sentinel/recover.py` refuses a second restart of the same container until
`cooldown_seconds` (60 by default) have passed since the last attempt, even a failed one. The clock is
`time.monotonic()`, which never jumps backwards, so a change to the server's clock can't break it.

- **A restart loop hides the real problem.** If the service crashes again at once, restarting it
  every 10 seconds fills the logs with restarts, keeps wiping the evidence, and can overload the
  service's dependencies just as they try to recover. This is the same idea as Kubernetes'
  `CrashLoopBackOff`.
- **By then a human is already involved.** The incident and the DOWN alert open at the threshold,
  before the first restart, so the cooldown never delays the alert.
- **Proof:** `test_cooldown_refuses_a_second_restart_too_soon`,
  `test_a_failed_restart_still_starts_the_cooldown`, and the run below.

### A real run: a service that a restart can't fix

Measured on Dec 24, 2026. The stand-in "service" was a container named `demo-service` running
`python -m http.server`, which answers `404` on `/health` however often it is restarted, like a bad
deploy. Sentinel ran with a 2-second interval and a 20-second cooldown (heartbeat lines removed):

```
2026-12-24 09:29:57  DOWN  demo-service  HTTP 404  (3.2 ms)  [fail 1]
2026-12-24 09:29:59  DOWN  demo-service  HTTP 404  (3.2 ms)  [fail 2]
2026-12-24 09:30:01  DOWN  demo-service  HTTP 404  (4.0 ms)  [fail 3]
2026-12-24 09:30:01  ALERT [log only]  DOWN demo-service: 3 failed checks in a row (HTTP 404). Incident opened.
2026-12-24 09:30:11  HEAL  demo-service  docker restart demo-service: restarted
2026-12-24 09:30:13  DOWN  demo-service  HTTP 404  (3.5 ms)  [fail 4]
2026-12-24 09:30:13  WAIT  demo-service  restarted recently, next restart allowed in 8s
   ... WAIT every 2 seconds ...
2026-12-24 09:30:31  HEAL  demo-service  docker restart demo-service: restarted
   ...
2026-12-24 09:30:51  HEAL  demo-service  docker restart demo-service: restarted
   ...
2026-12-24 09:31:01  DOWN  demo-service  HTTP 404  (2.5 ms)  [fail 18]
```

In 64 seconds: 18 failed checks, 3 restarts (one per cooldown, not 18), and exactly 1 alert. That is
the cooldown doing its job. The same run also showed three of the limits below: the restart took
10 seconds and checking paused while it ran, nobody was told that the restarts weren't helping, and
when Sentinel was stopped the still-open incident left no line in `incidents.log`.

## 3. What can't it fix?

### Failures a restart doesn't cure

A restart only clears what lives in the container's memory. It does nothing for:

- **Bad code or bad config** that fails again at once (the run above).
- **A dependency that is down,** like a database or an outside API. The service restarts and is still
  broken.
- **A full disk, an expired certificate, a wrong DNS record, or no memory left on the host.**
- **The host itself going down.** Sentinel runs on the same machine, so it goes down too and can't
  send an alert. Only a watcher somewhere else can catch that: on AWS, a CloudWatch alarm on the
  missing heartbeat (see the roadmap).

For all of these, the cooldown keeps the restarts slow and the DOWN alert brings in a human.

### Gaps in Sentinel itself

These are honest limits of the current code, each one shown by a test or a real run:

| Limit | What happens | Proof | Fix I'd make |
|---|---|---|---|
| No escalation | If restarts keep failing to help, the first DOWN alert is the only one. | `test_a_failed_restart_sends_no_extra_alert`, the run above | Alert again after N restarts that didn't help, or when `docker restart` itself fails |
| Open incidents live in memory | If Sentinel restarts in the middle of an outage, that outage is never written down. | `test_an_open_incident_is_lost_if_sentinel_restarts_mid_outage`, the run above | Save open incidents to the `/data` volume and reload them at startup |
| One slow restart pauses every check | Checks run one after another, and `docker restart` blocks for up to 30 seconds. In the run above it took 10 seconds, because the stand-in ignores the stop signal. With 10 services, the other 9 go unchecked meanwhile. | the run above | Run restarts in a background thread or as a separate worker |
| It restarts forever | It never gives up, so a dead service is restarted once a minute until someone acts. | `test_a_service_a_restart_cant_fix_gets_one_restart_per_cooldown_and_one_alert` | Stop after N tries and mark the service as needing a human |
| A network problem looks like an outage | If Sentinel can't reach a healthy service (a firewall rule, a network split), it restarts it anyway. | reading `handle_result`: it only knows "the check failed" | Check from more than one place before acting, as real uptime services do |
| Healthy endpoint, broken app | `/health` answering 200 only proves `/health` works. An app whose real pages are failing looks fine. | `check_http` only looks at the status code | A deeper health check that touches the database, or checks of real user pages |
| Docker socket | Whoever controls the Sentinel container controls every container on the host. | `docker-compose.yml` | A restricted socket proxy, or run Sentinel on the host |
