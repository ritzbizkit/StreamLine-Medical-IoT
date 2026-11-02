import edge_sensor
from triage import URGENT_HR, classify


class FailingClient:
    def __init__(self, exc=ConnectionError("network down")):
        self.exc = exc
        self.publish_attempts = 0

    def connect(self):
        raise self.exc

    def publish(self, *_args, **_kwargs):
        self.publish_attempts += 1
        raise self.exc


class WorkingClient:
    def __init__(self):
        self.published = []

    def connect(self):
        return True

    def publish(self, topic, payload, qos):
        self.published.append((topic, payload, qos))
        return True


class TestCloudLink:
    def test_publish_returns_false_instead_of_raising_when_offline(self, monkeypatch):
        link = edge_sensor.CloudLink()
        monkeypatch.setattr(link, "_build_client", lambda: FailingClient())
        assert link.publish({"heart_rate": 80}) is False
        assert link.connected is False

    def test_publish_failure_drops_the_link_rather_than_propagating(self, monkeypatch):
        client = WorkingClient()
        link = edge_sensor.CloudLink()
        monkeypatch.setattr(link, "_build_client", lambda: client)
        assert link.publish({"heart_rate": 80}) is True

        def boom(*_a, **_k):
            raise ConnectionError("dropped")

        client.publish = boom
        assert link.publish({"heart_rate": 80}) is False
        assert link.connected is False

    def test_reconnect_is_backed_off_not_attempted_every_reading(self, monkeypatch):
        attempts = []
        monkeypatch.setattr(
            edge_sensor.CloudLink,
            "_build_client",
            lambda self: attempts.append(1) or FailingClient(),
        )
        link = edge_sensor.CloudLink()
        for _ in range(5):
            link.publish({"heart_rate": 80})
        assert len(attempts) == 1, "should back off, not retry on every reading"

    def test_a_working_link_publishes_the_reading(self, monkeypatch):
        client = WorkingClient()
        link = edge_sensor.CloudLink()
        monkeypatch.setattr(link, "_build_client", lambda: client)
        link.publish({"heart_rate": 155})
        assert len(client.published) == 1
        assert client.published[0][0] == edge_sensor.TOPIC


class TestLocalAlerting:
    def test_a_critical_reading_is_recognised_without_any_network(self):
        # The resume claim this backs: local alerts do not depend on the cloud.
        assert classify(URGENT_HR).is_critical

    def test_sampled_readings_carry_a_device_not_a_patient_identifier(self):
        reading = edge_sensor.sample_vitals()
        assert "device_id" in reading
        assert "patient_id" not in reading
