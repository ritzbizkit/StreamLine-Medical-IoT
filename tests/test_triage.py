import pytest

from triage import ELEVATED_HR, LEVEL_URGENT, URGENT_HR, classify


class TestClassify:
    @pytest.mark.parametrize("hr,status", [(60, "NORMAL"), (99, "NORMAL")])
    def test_normal_range(self, hr, status):
        assert classify(hr).status == status

    @pytest.mark.parametrize("hr", [100, 110, 119])
    def test_elevated_range(self, hr):
        assert classify(hr).status == "STABLE-ELEVATED"

    @pytest.mark.parametrize("hr", [120, 150, 200])
    def test_urgent_range(self, hr):
        assert classify(hr).status == "URGENT"

    def test_the_urgent_boundary_is_inclusive(self):
        assert classify(URGENT_HR).level == LEVEL_URGENT
        assert classify(URGENT_HR - 1).level != LEVEL_URGENT

    def test_accepts_a_numeric_string(self):
        assert classify("155").status == "URGENT"

    @pytest.mark.parametrize("value", [None, "", "abc", {}])
    def test_unusable_reading_is_not_escalated_and_does_not_raise(self, value):
        decision = classify(value)
        assert decision.status == "UNKNOWN"
        assert not decision.is_critical


class TestTierAgreement:
    def test_bedside_alert_fires_on_exactly_the_cloud_urgent_rule(self):
        # The regression this guards: the edge used to alert above 150 while
        # the cloud called anything above 120 urgent, so 130 was urgent in the
        # cloud and silent at the bedside.
        for hr in range(50, 201):
            assert classify(hr).is_critical == (hr >= URGENT_HR), hr

    def test_thresholds_are_ordered(self):
        assert ELEVATED_HR < URGENT_HR
