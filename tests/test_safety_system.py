"""
Unit Tests for the IoT & AI Crowd Safety and Risk Prediction System.
Uses Python's standard unittest library.
"""
import unittest
from datetime import datetime, timezone, timedelta

from crowd_safety.exceptions import ValidationError
from crowd_safety.models import RiskLevel
from crowd_safety.sensor import CrowdSensor
from crowd_safety.engine import DataValidator, CrowdMonitorEngine


class TestCrowdSensor(unittest.TestCase):
    """Verifies features of the CrowdSensor IoT mock device."""

    def setUp(self):
        self.sensor = CrowdSensor(
            sensor_id="node_001",
            location="Gate A",
            base_headcount=100,
            volatility=5,
        )

    def test_normal_reading_schema(self):
        """Verifies that generated healthy readings conform to the expected format and bounds."""
        reading = self.sensor.generate_reading()
        self.assertIn("timestamp", reading)
        self.assertEqual(reading["sensor_id"], "node_001")
        self.assertEqual(reading["location"], "Gate A")
        self.assertIsInstance(reading["current_headcount"], int)
        self.assertTrue(90 <= reading["current_headcount"] <= 110)

    def test_corrupted_reading_generation(self):
        """Checks behavior of the sensor when requested to corrupt data (for testing limits)."""
        # Run multiple times to cover different random corruption types
        found_corruption = False
        for _ in range(50):
            reading = self.sensor.generate_reading(corrupt=True)
            # Check if any standard expectation was subverted
            has_negative = reading.get("current_headcount", 0) < 0
            missing_headcount = "current_headcount" not in reading
            missing_sensor = "sensor_id" not in reading
            invalid_type = not isinstance(reading.get("current_headcount", 0), int)
            has_future = False
            if "timestamp" in reading:
                try:
                    ts = datetime.fromisoformat(reading["timestamp"])
                    if ts > datetime.now(timezone.utc) + timedelta(minutes=10):
                        has_future = True
                except Exception:
                    pass

            if has_negative or missing_headcount or missing_sensor or invalid_type or has_future:
                found_corruption = True
                break

        self.assertTrue(found_corruption, "Failed to generate any simulated corrupt readings.")


class TestDataValidator(unittest.TestCase):
    """Validates the data sanitization layer inside the engine."""

    def test_valid_payload_parsing(self):
        """Validates that correct payloads are cleanly transformed into CrowdTelemetry models."""
        now = datetime.now(timezone.utc)
        payload = {
            "timestamp": now.isoformat(),
            "sensor_id": "sensor_x",
            "location": "Aisle 3",
            "current_headcount": "234",  # Test string representation of int
        }
        telemetry = DataValidator.validate_and_sanitize(payload)
        self.assertEqual(telemetry.sensor_id, "sensor_x")
        self.assertEqual(telemetry.location, "Aisle 3")
        self.assertEqual(telemetry.current_headcount, 234)
        # Parse output timestamp matches input
        self.assertAlmostEqual(
            (telemetry.timestamp - now).total_seconds(), 0, places=2
        )

    def test_missing_fields(self):
        """Ensures that missing keys trigger ValidationError."""
        payload = {
            "sensor_id": "sensor_x",
            "location": "Aisle 3",
            "current_headcount": 234,
        }
        with self.assertRaises(ValidationError):
            DataValidator.validate_and_sanitize(payload)

    def test_negative_values(self):
        """Ensures logic rejects negative headcount reporting."""
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sensor_id": "sensor_x",
            "location": "Aisle 3",
            "current_headcount": -12,
        }
        with self.assertRaises(ValidationError) as ctx:
            DataValidator.validate_and_sanitize(payload)
        self.assertIn("cannot be negative", str(ctx.exception))

    def test_future_timings(self):
        """Ensures validation captures rogue/future timestamp values."""
        future_time = datetime.now(timezone.utc) + timedelta(minutes=5)
        payload = {
            "timestamp": future_time.isoformat(),
            "sensor_id": "sensor_x",
            "location": "Aisle 3",
            "current_headcount": 100,
        }
        with self.assertRaises(ValidationError) as ctx:
            DataValidator.validate_and_sanitize(payload)
        self.assertIn("timestamp is in the future", str(ctx.exception))

    def test_empty_strings(self):
        """Validates empty locations or sensor IDs are rejected."""
        payload_empty_loc = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sensor_id": "sensor_x",
            "location": "   ",
            "current_headcount": 100,
        }
        with self.assertRaises(ValidationError):
            DataValidator.validate_and_sanitize(payload_empty_loc)


class TestCrowdMonitorEngine(unittest.TestCase):
    """Focuses on risk mathematics: headcount, velocity, acceleration and state transitions."""

    def test_kinetics_velocity_and_acceleration_math(self):
        """
        Tests the numerical physics module: rate of change (velocity) and escalation (acceleration).
        Reading sequence (spaced by 10s):
        - t=0s,  hc=100  -> Velocity=0, Accel=0
        - t=10s, hc=150 -> Velocity=(150-100)/10 = 5.0, Accel=0
        - t=20s, hc=180 -> Velocity=(180-150)/10 = 3.0, Accel=(3.0 - 5.0)/10 = -0.2
        """
        engine = CrowdMonitorEngine(
            medium_threshold=200,
            high_threshold=500,
            critical_velocity=8.0,
            critical_acceleration=2.0,
        )

        base_time = datetime.now(timezone.utc) - timedelta(minutes=5)

        # Ingestion 1
        res1 = engine.ingest_reading({
            "timestamp": base_time.isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 100,
        })
        self.assertEqual(res1.headcount_velocity, 0.0)
        self.assertEqual(res1.headcount_acceleration, 0.0)

        # Ingestion 2 (+10s)
        t2 = base_time + timedelta(seconds=10)
        res2 = engine.ingest_reading({
            "timestamp": t2.isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 150,
        })
        self.assertEqual(res2.headcount_velocity, 5.0)  # +50 people / 10 sec
        self.assertEqual(res2.headcount_acceleration, 0.0)  # Only 2 readings; fallback to 0.0

        # Ingestion 3 (+20s)
        t3 = base_time + timedelta(seconds=20)
        res3 = engine.ingest_reading({
            "timestamp": t3.isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 180,
        })
        self.assertEqual(res3.headcount_velocity, 3.0)  # +30 people / 10 sec
        self.assertAlmostEqual(res3.headcount_acceleration, -0.2)  # delta velocity / 10 sec = (3.0-5.0)/10 = -0.2

    def test_risk_transitions(self):
        """Verifies state machine maps thresholds to low, medium, and high risks correctly."""
        engine = CrowdMonitorEngine(
            medium_threshold=200,
            high_threshold=500,
            critical_velocity=8.0,
            critical_acceleration=2.0,
        )
        base_time = datetime.now(timezone.utc) - timedelta(minutes=5)

        # 1. LOW Risk State (hc < 200, velocity low)
        res_low = engine.ingest_reading({
            "timestamp": base_time.isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 50,
        })
        self.assertEqual(res_low.risk_level, RiskLevel.LOW)

        # 2. MEDIUM Risk State (hc >= 200, hc < 500)
        res_med = engine.ingest_reading({
            "timestamp": (base_time + timedelta(seconds=50)).isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 250,
        })
        self.assertEqual(res_med.risk_level, RiskLevel.MEDIUM)

        # 3. HIGH Risk State (hc >= 500)
        res_high = engine.ingest_reading({
            "timestamp": (base_time + timedelta(seconds=100)).isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 550,
        })
        self.assertEqual(res_high.risk_level, RiskLevel.HIGH)

    def test_surging_escalation_risk(self):
        """
        Verifies that high acceleration/velocity triggers HIGH Risk
        even if headcount is below the absolute high threshold.
        """
        engine = CrowdMonitorEngine(
            medium_threshold=200,
            high_threshold=500,
            critical_velocity=5.0,  # lowered to trigger surging
            critical_acceleration=1.5,
        )
        base_time = datetime.now(timezone.utc) - timedelta(minutes=5)

        # Initial readings establish baseline
        engine.ingest_reading({
            "timestamp": base_time.isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 100,
        })

        engine.ingest_reading({
            "timestamp": (base_time + timedelta(seconds=2)).isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 110,
        })  # Velocity = 5.0 p/s

        # Sudden massive crowd injection after 2 seconds:
        # Headcount changes from 110 -> 210 (+100 people in 2 seconds)
        # Velocity = 100 / 2 = 50.0 p/s
        # Acceleration = (50.0 - 5.0) / 2.0 = 22.5 p/s^2 (crit is 1.5)
        # Headcount is 210 (above medium 200, but below absolute high 500)
        # Should return HIGH due to kinematic surge metrics.
        res = engine.ingest_reading({
            "timestamp": (base_time + timedelta(seconds=4)).isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 210,
        })

        self.assertEqual(res.risk_level, RiskLevel.HIGH)
        self.assertIn("CRITICAL ACTION REQUIRED", res.recommended_action)

    def test_zero_density_handling(self):
        """Verifies zero crowd densities are handled properly without exceptions."""
        engine = CrowdMonitorEngine()
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sensor_id": "sensor_1",
            "location": "Main Hall",
            "current_headcount": 0,
        }
        res = engine.ingest_reading(payload)
        self.assertIsNotNone(res)
        self.assertEqual(res.current_headcount, 0)
        self.assertEqual(res.risk_level, RiskLevel.LOW)


if __name__ == "__main__":
    unittest.main()
