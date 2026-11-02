"""StreamLine cloud service: triage of incoming telemetry.

Runs on an EC2 instance. Subscribes to the vitals topic, assigns a triage
level to each reading using the rules in `triage.py` — the same rules the edge
node uses for its local alert — and republishes the decision for a clinician
view.

Triage is a fixed threshold table, not a model. Readings are handled one at a
time; there is no queue or ranking across devices.

Configuration comes from the environment:
    STREAMLINE_ENDPOINT, STREAMLINE_CA, STREAMLINE_CERT, STREAMLINE_KEY
"""

import json
import os
import time

from triage import classify

CLIENT_ID = os.environ.get("STREAMLINE_CLOUD_CLIENT_ID", "StreamLine_Cloud_Brain")
ENDPOINT = os.environ.get(
    "STREAMLINE_ENDPOINT", "al312bhfmjvjc-ats.iot.us-east-1.amazonaws.com"
)
CA_PATH = os.environ.get("STREAMLINE_CA", "AmazonRootCA1.pem")
CERT_PATH = os.environ.get("STREAMLINE_CERT", "certificate.pem.crt")
KEY_PATH = os.environ.get("STREAMLINE_KEY", "private.pem.key")

PORT = 8883  # MQTT over TLS
INPUT_TOPIC = "health/vitals"
TRIAGE_TOPIC = "health/triage"


def build_report(payload: dict) -> dict:
    """Turn one telemetry message into a triage report for the dashboard.

    Telemetry carries a device identifier, not a patient one: no patient
    identity is transmitted at any point, so there is nothing to re-identify.
    """
    decision = classify(payload.get("heart_rate"))
    return {
        "device_id": payload.get("device_id", "unknown-device"),
        "heart_rate": payload.get("heart_rate"),
        "triage_level": decision.level,
        "status": decision.status,
        "recommendation": decision.message,
        "timestamp": time.time(),
    }


def make_handler(client):
    def on_message_received(_client, _userdata, message):
        # One malformed message must not take down the subscriber.
        try:
            payload = json.loads(message.payload)
        except (ValueError, TypeError) as exc:
            print(f"[warn] discarding unparseable message: {exc}")
            return

        if not isinstance(payload, dict):
            print("[warn] discarding message that is not an object")
            return

        report = build_report(payload)
        print(f"[in ] {payload.get('heart_rate')} bpm from {report['device_id']}")

        try:
            client.publish(TRIAGE_TOPIC, json.dumps(report), 0)
            print(f"[out] level {report['triage_level']} {report['status']}")
        except Exception as exc:
            print(f"[warn] could not publish triage decision: {exc}")

    return on_message_received


def main() -> int:
    from AWSIoTPythonSDK.MQTTLib import AWSIoTMQTTClient

    client = AWSIoTMQTTClient(CLIENT_ID)
    client.configureEndpoint(ENDPOINT, PORT)
    client.configureCredentials(CA_PATH, KEY_PATH, CERT_PATH)
    client.configureMQTTOperationTimeout(10)

    print(f"Connecting to {ENDPOINT}:{PORT}...")
    client.connect()
    client.subscribe(INPUT_TOPIC, 1, make_handler(client))
    print(f"Subscribed to {INPUT_TOPIC}. Publishing decisions to {TRIAGE_TOPIC}.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down.")
        client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
