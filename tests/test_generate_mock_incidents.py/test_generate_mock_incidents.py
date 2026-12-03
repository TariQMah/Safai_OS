"""Unit tests for scripts/generate_mock_incidents.py."""

import importlib.util
import json
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

_MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "generate_mock_incidents.py"

_spec = importlib.util.spec_from_file_location(
    "generate_mock_incidents", _MODULE_PATH
)
_module = importlib.util.module_from_spec(_spec)
sys.modules["generate_mock_incidents"] = _module
_spec.loader.exec_module(_module)

generate_incidents = _module.generate_incidents
CITY_BOUNDS = _module.CITY_BOUNDS
SEVERITIES = _module.SEVERITIES
STATUSES = _module.STATUSES
WASTE_CATEGORIES = _module.WASTE_CATEGORIES

REQUIRED_KEYS = {
    "id",
    "title",
    "waste_category",
    "severity",
    "status",
    "latitude",
    "longitude",
    "reported_at",
    "citizen_id",
    "assigned_driver_id",
}

# UUIDs and reported_at are intentionally unseeded, so determinism checks
# compare only the fields driven by the seeded random generator.
UNSEEDED_KEYS = {"id", "citizen_id", "reported_at", "assigned_driver_id"}


def _is_uuidv4(value):
    try:
        parsed = uuid.UUID(str(value), version=4)
    except (ValueError, AttributeError, TypeError):
        return False
    return str(parsed) == str(value) and parsed.version == 4


def _seeded_part(incidents):
    return [
        {key: value for key, value in incident.items() if key not in UNSEEDED_KEYS}
        for incident in incidents
    ]


def test_generate_incidents_returns_requested_count_with_all_keys():
    incidents = generate_incidents(5, seed=42)
    assert len(incidents) == 5
    for incident in incidents:
        assert set(incident) == REQUIRED_KEYS


def test_ids_are_uuidv4():
    for incident in generate_incidents(20, seed=7):
        assert _is_uuidv4(incident["id"])
        assert _is_uuidv4(incident["citizen_id"])


def test_assigned_driver_id_none_when_reported():
    incidents = generate_incidents(200, seed=7)
    assert any(incident["status"] == "reported" for incident in incidents)
    assert any(incident["status"] != "reported" for incident in incidents)
    for incident in incidents:
        if incident["status"] == "reported":
            assert incident["assigned_driver_id"] is None
        else:
            assert _is_uuidv4(incident["assigned_driver_id"])


def test_enums_and_coordinate_bounds():
    bounds = list(CITY_BOUNDS.values())
    for incident in generate_incidents(100, seed=11):
        assert incident["waste_category"] in WASTE_CATEGORIES
        assert incident["severity"] in SEVERITIES
        assert incident["status"] in STATUSES
        assert any(
            lat_min <= incident["latitude"] <= lat_max
            and lon_min <= incident["longitude"] <= lon_max
            for lat_min, lat_max, lon_min, lon_max in bounds
        )


def test_seed_is_deterministic():
    first = generate_incidents(10, seed=42)
    second = generate_incidents(10, seed=42)
    assert _seeded_part(first) == _seeded_part(second)
    assert _seeded_part(generate_incidents(10, seed=43)) != _seeded_part(first)


def test_cli_writes_json_with_count_and_output(tmp_path):
    output = tmp_path / "incidents.json"
    result = subprocess.run(
        [sys.executable, str(_MODULE_PATH), "--count", "5", "--output", str(output)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(output.read_text(encoding="utf-8"))
    assert len(data) == 5
    assert all(set(item) == REQUIRED_KEYS for item in data)


def test_cli_seed_is_reproducible(tmp_path):
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for output in (first, second):
        result = subprocess.run(
            [
                sys.executable,
                str(_MODULE_PATH),
                "--count",
                "5",
                "--seed",
                "3",
                "--output",
                str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
    first_data = json.loads(first.read_text(encoding="utf-8"))
    second_data = json.loads(second.read_text(encoding="utf-8"))
    assert _seeded_part(first_data) == _seeded_part(second_data)


@pytest.mark.parametrize("count", ["0", "-1"])
def test_cli_rejects_count_at_or_below_zero(count, tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            str(_MODULE_PATH),
            "--count",
            count,
            "--output",
            str(tmp_path / "out.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "--count must be at least 1." in result.stderr
