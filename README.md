# StreamLine — Edge-Cloud Medical IoT Triage

A prototype split across two tiers, built around one constraint: **a bedside
alert must not depend on the network.** Every reading is evaluated on the
device and a critical alert is raised locally before any network call is
attempted, so losing connectivity can delay the cloud's record of a reading
but cannot suppress the alert a clinician in the room depends on.

The cloud tier adds what the device cannot do on its own — a durable record and
a view across devices — without being in the path of the urgent case.

## Architecture

| Tier | Runs on | Responsibility |
| --- | --- | --- |
| Edge node | Bedside device (laptop in this prototype) | Samples vitals, evaluates them locally, raises critical alerts, publishes telemetry best-effort |
| AWS IoT Core | Managed | Broker; mutual-TLS endpoint on port 8883 |
| Cloud service | EC2 | Subscribes to telemetry, assigns a triage level, republishes for a clinician view |

Both tiers import their thresholds from `triage.py`, so they cannot disagree
about what counts as urgent. They previously did: the edge alerted above
150 bpm while the cloud called anything above 120 bpm urgent, which meant a
reading of 130 was urgent in the cloud and silent at the bedside.

## Behaviour when the network fails

- A connection failure at startup is **not** fatal. The node reports itself
  offline and keeps monitoring.
- A publish failure drops the link and schedules a reconnect; it never
  interrupts the monitoring loop.
- Reconnection backs off from 2s to a 60s ceiling rather than retrying on
  every reading.
- Undelivered readings are reported on the local console. **They are not
  buffered for later delivery** — see *Limitations*.

This behaviour is covered by tests that stub the MQTT client, so it is checked
on every push rather than asserted in prose.

## Security and data handling

- Mutual TLS with per-device X.509 certificates (device certificate, private
  key, Amazon root CA) over MQTT on port 8883.
- **Telemetry carries a device identifier, not a patient one.** No patient
  identity is transmitted at any point, so there is nothing to re-identify.
  This is not the same as de-identification: no identifying data is collected
  in the first place.
- Credentials are read from the paths below and are excluded by `.gitignore`.
  Never commit them.

## Running it

```bash
pip install -r requirements.txt
```

Place your AWS IoT credentials in the project root (or point the environment
variables elsewhere):

| Variable | Default |
| --- | --- |
| `STREAMLINE_ENDPOINT` | the account's AWS IoT ATS endpoint |
| `STREAMLINE_CA` | `AmazonRootCA1.pem` |
| `STREAMLINE_CERT` | `certificate.pem.crt` |
| `STREAMLINE_KEY` | `private.pem.key` |

Then, in two terminals:

```bash
python cloud_triage.py   # on EC2
python edge_sensor.py    # on the bedside device
```

## Triage rules

| Heart rate (bpm) | Level | Status |
| --- | --- | --- |
| ≥ 120 | 2 | URGENT — raises a local alert at the bedside |
| 100–119 | 3 | STABLE-ELEVATED |
| < 100 | 5 | NORMAL |
| unreadable | 5 | UNKNOWN |

Lower level means higher acuity, following the usual 1–5 convention.

## Limitations

Worth being explicit about what this prototype is not:

- **Triage is a fixed threshold table, not a model.** It reads heart rate
  only; blood pressure is transmitted but not used in the decision.
- **There is no prioritisation across devices.** Each reading is classified on
  its own; there is no queue, ranking or comparison between patients.
- **Readings produced while offline are lost.** They are reported locally but
  not queued for delivery when the link returns. A store-and-forward buffer is
  the obvious next step.
- **Vitals are simulated**, not read from a real sensor.
- The AWS IoT Device SDK v1 used here is in maintenance; new work should use
  `awsiotsdk` (v2).
- This is a student prototype and is not a medical device.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest tests -v
```

Tests and a compile check run on every push via GitHub Actions. The tests stub
the MQTT client, so the offline paths are exercised without AWS credentials.

## Prototype evidence

![Edge layer](Prototype%20Evidence%20%231%20(Edge%20Layer).png)

![Cloud intelligence](Prototype%20Evidence%20%232%20(Cloud%20Intelligence).png)

![Infrastructure](Infrastructure%20Proof.png)

These screenshots predate the reconnect handling and shared thresholds
described above.
