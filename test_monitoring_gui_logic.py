import pytest
from monitoring_gui import validate_pressure


@pytest.mark.parametrize("value,expected", [
    (3,  None),
    (4,  4),
    (5,  5),
    (24, 24),
    (25, 25),
    (26, None),
])
def test_validate_pressure(value, expected):
    assert validate_pressure(value) == expected
