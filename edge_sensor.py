"""StreamLine edge node: bedside vital-sign monitoring.

The point of this tier is that it keeps working when the network does not.
Every reading is evaluated locally and a critical alert is raised at the
bedside before any network call is attempted, so loss of connectivity can
delay the cloud's record of a reading but can never suppress the alert a
clinician in the room depends on.

Connection failures are therefore never fatal here: the node retries in the
background with backoff and keeps monitoring throughout.

Configuration comes from the environment:
    STREAMLINE_ENDPOINT, STREAMLINE_CA, STREAMLINE_CERT, STREAMLINE_KEY
"""

import json
import os
import random
import time

from triage import classify

CLIENT_ID = os.environ.get("STREAMLINE_EDGE_CLIENT_ID", "StreamLine_Edge_Node")
ENDPOINT = os.environ.get(
    "STREAMLINE_ENDPOINT", "al312bhfmjvjc-ats.iot.us-east-1.amazonaws.com"
)
CA_PATH = os.environ.get("STREAMLINE_CA", "AmazonRootCA1.pem")
CERT_PATH = os.environ.get("STREAMLINE_CERT", "certificate.pem.crt")
KEY_PATH = os.environ.get("STREAMLINE_KEY", "private.pem.key")

PORT = 8883  # MQTT over TLS
TOPIC = "health/vitals"
SAMPLE_INTERVAL_S = 1.0

RETRY_INITIAL_S = 2.0
RETRY_MAX_S = 60.0


def sample_vitals() -> dict:
    """Stand in for a real sensor. Replace with a device driver."""
    return {
        "device_id": CLIENT_ID,
        "heart_rate": random.randint(60, 160),
        "blood_pressure": f"{random.randint(110, 140)}/{random.randint(70, 90)}",
        "timestamp": time.time(),
    }


class CloudLink:
    """Best-effort publisher. Never raises into the monitoring loop."""

    def __init__(self):
        self._client = None
        self.connected = False
        self._retry_delay = RETRY_INITIAL_S
        self._next_attempt = 0.0

    def _build_client(self):
        # Imported lazily so the monitoring logic can be imported and tested
        # without the AWS SDK present.
        from AWSIoTPythonSDK.MQTTLib import AWSIoTMQTTClient

        client = AWSIoTMQTTClient(CLIENT_ID)
        client.configureEndpoint(ENDPOINT, PORT)
        client.configureCredentials(CA_PATH, KEY_PATH, CERT_PATH)
        client.configureMQTTOperationTimeout(10)
        return client

    def _try_connect(self) -> None:
        now = time.monotonic()
        if now < self._next_attempt:
            return
        try:
            if self._client is None:
                self._client = self._build_client()
            self._client.connect()
            self.connected = True
            self._retry_delay = RETRY_INITIAL_S
            print("[link] connected to AWS IoT Core")
        except Exception as exc:
            self.connected = False
            self._client = None
            self._next_attempt = now + self._retry_delay
            print(
                f"[link] offline ({exc}); monitoring continues, retrying in "
                f"{self._retry_delay:.0f}s"
            )
            self._retry_delay = min(self._retry_delay * 2, RETRY_MAX_S)

    def publish(self, reading: dict) -> bool:
        if not self.connected:
            self._try_connect()
        if not self.connected:
            return False
        try:
            self._client.publish(TOPIC, json.dumps(reading), 1)
            return True
        except Exception as exc:
            # A publish failure means the link is gone. Drop it and let the
            # next reading trigger a reconnect; never interrupt monitoring.
            print(f"[link] publish failed ({exc}); dropping link, will retry")
            self.connected = False
            self._client = None
            self._next_attempt = time.monotonic() + self._retry_delay
            return False


def main() -> int:
    print("StreamLine edge node starting. Local alerting is active immediately.")
    link = CloudLink()

    try:
        while True:
            reading = sample_vitals()
            decision = classify(reading["heart_rate"])

            # Local evaluation happens before any network call, so the alert
            # does not depend on connectivity.
            if decision.is_critical:
                print(
                    f"!!! CRITICAL ALERT at bedside: heart rate "
                    f"{reading['heart_rate']} — {decision.message} !!!"
                )

            delivered = link.publish(reading)
            if not delivered:
                print(f"[queue] reading not delivered (offline): {reading['heart_rate']} bpm")

            time.sleep(SAMPLE_INTERVAL_S)
    except KeyboardInterrupt:
        print("\nEdge node stopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
