import json

from cloud_triage import build_report, make_handler


class RecordingClient:
    def __init__(self):
        self.published = []

    def publish(self, topic, payload, qos):
        self.published.append((topic, json.loads(payload), qos))


class Message:
    def __init__(self, payload):
        self.payload = payload


class TestBuildReport:
    def test_applies_the_shared_triage_rules(self):
        assert build_report({"heart_rate": 155})["status"] == "URGENT"

    def test_falls_back_when_no_device_identifier_is_present(self):
        assert build_report({"heart_rate": 80})["device_id"] == "unknown-device"

    def test_report_carries_no_patient_identifier(self):
        assert "patient_id" not in build_report({"heart_rate": 80, "device_id": "d1"})


class TestHandler:
    def test_publishes_a_decision_for_a_valid_message(self):
        client = RecordingClient()
        make_handler(client)(None, None, Message(json.dumps({"heart_rate": 150}).encode()))
        assert len(client.published) == 1
        assert client.published[0][1]["status"] == "URGENT"

    def test_malformed_json_is_discarded_without_raising(self):
        client = RecordingClient()
        make_handler(client)(None, None, Message(b"{not json"))
        assert client.published == []

    def test_a_non_object_payload_is_discarded(self):
        client = RecordingClient()
        make_handler(client)(None, None, Message(b"[1, 2, 3]"))
        assert client.published == []

    def test_a_publish_failure_does_not_kill_the_subscriber(self):
        class Broken:
            def publish(self, *_a, **_k):
                raise RuntimeError("broker gone")

        make_handler(Broken())(None, None, Message(json.dumps({"heart_rate": 80}).encode()))
