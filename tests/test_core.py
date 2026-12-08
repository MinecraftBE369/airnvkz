from app.core.aqi import category, compute_aqi, is_black_sky, sub_index
from app.core.correction import correct_community_pm, relative_error, validate
from app.core.idw import idw_grid


def test_pm25_breakpoints():
    assert sub_index("pm25", 0) == 0
    assert sub_index("pm25", 9.0) == 50
    assert sub_index("pm25", 35.4) == 100
    assert sub_index("pm25", 55.5) == 151
    assert sub_index("pm25", 600) == 500


def test_aqi_takes_max_and_dominant():
    aqi, dom = compute_aqi(pm25=10, pm10=200, no2=50)
    assert dom == "pm10" and aqi > 100


def test_aqi_none():
    assert compute_aqi() == (None, None)
    assert category(None) is None


def test_categories_and_black_sky():
    assert category(40).key == "good"
    assert category(120).key == "sensitive"
    assert category(151).key == "unhealthy"
    assert is_black_sky(151) and not is_black_sky(150)


def test_validate_rejects_bad_values():
    assert validate(-5, 20) == (None, 20)
    assert validate(50, 20) == (20, 20)


def test_humidity_correction_reduces_wet_readings():
    dry = correct_community_pm(40, 60, 30)[0]
    wet = correct_community_pm(40, 60, 95)[0]
    assert wet < dry
    assert correct_community_pm(40, 60, None) == (40, 60)


def test_relative_error():
    r = relative_error([10, 20, 30], [10, 20, 30])
    assert r["mae"] == 0 and r["r"] == 1.0


def test_idw_exact_at_station_and_bounds():
    g = idw_grid([(53.7, 87.0, 10), (53.8, 87.2, 90)], (53.7, 87.0, 53.8, 87.2), nx=5, ny=5)
    v = g["values"]
    assert abs(v[0][0] - 10) < 1 and abs(v[-1][-1] - 90) < 1
    assert all(10 <= x <= 90 for row in v for x in row)
