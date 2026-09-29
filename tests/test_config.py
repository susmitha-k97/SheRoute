from pydantic import ValidationError

from sheroute.config import Settings, get_settings


def test_default_weights_sum_to_one():
    settings = Settings()
    total = sum(settings.scoring_weights().values())
    assert abs(total - 1.0) < 1e-9
    assert abs(settings.route_alpha + settings.route_beta - 1.0) < 1e-9


def test_invalid_weights_rejected():
    try:
        Settings(weight_accident=1, weight_severity=1, weight_infrastructure=0, weight_community=0)
        assert False, "expected ValidationError"
    except ValidationError:
        pass


def test_get_settings_loads():
    settings = get_settings()
    assert settings.snap_radius_m > 0
