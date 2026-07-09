"""
IoT Crowd Sensor Simulator.
Simulates a physical IoT sensor nodes reporting telemetry in real-time.
Supports random walk simulation, surging crowd scenarios, and ingestion of faulty data patterns.
"""
import random
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional


class CrowdSensor:
    """
    Simulates a physical IoT crowd monitoring edge device.
    Uses a random walk algorithm with physical boundary constraints to simulate local headcount.
    Allows testing error handling by feeding corrupted/anomalous telemetry inputs.
    """

    def __init__(
        self,
        sensor_id: str,
        location: str,
        base_headcount: int = 50,
        volatility: int = 5,
        max_limit: int = 1500,
    ):
        """
        Initializes a crowd monitoring sensor node.

        Args:
            sensor_id: Unique string identifying the physical node.
            location: The physical site layout name where the sensor is mounted (e.g., 'North Gate').
            base_headcount: Starting headcount.
            volatility: Maximum step change in headcount per reading tick.
            max_limit: Physical carrying capacity of the sensor's monitoring zone.
        """
        self.sensor_id = sensor_id
        self.location = location
        self._current_headcount = max(0, base_headcount)
        self.volatility = volatility
        self.max_limit = max_limit
        self._surge_rate: int = 0  # Dynamic crowd rate change bias (e.g., positive surge on exit/entry events)

    @property
    def current_headcount(self) -> int:
        """Returns the current simulated headcount value."""
        return self._current_headcount

    def set_surge(self, rate_modifier: int) -> None:
        """
        Simulates a continuous entry or exit flow by biasing headcount trends.

        Args:
            rate_modifier: Positive/negative rate shift to apply per generation tick.
        """
        self._surge_rate = rate_modifier

    def generate_reading(
        self, corrupt: bool = False, force_headcount: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Generates a simulated telemetry payload.

        Args:
            corrupt: If True, randomly injects anomalies (missing fields, negative headcounts, type mismatch).
            force_headcount: For testing purposes, overrides simulation step with a fixed value.

        Returns:
            A raw dictionary payload representing the sensor's state.
        """
        if force_headcount is not None:
            self._current_headcount = max(0, force_headcount)
        else:
            # Random walk + surge bias
            step = random.randint(-self.volatility, self.volatility) + self._surge_rate
            self._current_headcount = max(0, min(self._current_headcount + step, self.max_limit))

        # Standard healthy telemetry payload
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sensor_id": self.sensor_id,
            "location": self.location,
            "current_headcount": self._current_headcount,
        }

        if not corrupt:
            return payload

        # Select a random anomaly scenario to mock corrupted hardware or transmission errors
        anomaly_scenario = random.choice([
            "negative_headcount",
            "missing_sensor_id",
            "missing_headcount",
            "future_timestamp",
            "type_mismatch",
            "empty_location",
        ])

        if anomaly_scenario == "negative_headcount":
            payload["current_headcount"] = -random.randint(1, 100)
        elif anomaly_scenario == "missing_sensor_id":
            payload.pop("sensor_id")
        elif anomaly_scenario == "missing_headcount":
            payload.pop("current_headcount")
        elif anomaly_scenario == "future_timestamp":
            # Add 2 hours into the future to trigger temporal validator error
            future_time = datetime.now(timezone.utc) + timedelta(hours=2)
            payload["timestamp"] = future_time.isoformat()
        elif anomaly_scenario == "type_mismatch":
            # Pass headcount as a non-castable string
            payload["current_headcount"] = "crowded_stadium"
        elif anomaly_scenario == "empty_location":
            payload["location"] = "   "  # Whitespace only

        return payload
