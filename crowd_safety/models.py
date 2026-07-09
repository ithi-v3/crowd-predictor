"""
Data models representing IoT sensor telemetry and predictive analytics outcomes.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RiskLevel(Enum):
    """Enumeration representing crowd risk levels."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class CrowdTelemetry:
    """Immutable data record representing a single telemetry update from an IoT sensor."""
    timestamp: datetime
    sensor_id: str
    location: str
    current_headcount: int


@dataclass(frozen=True)
class RiskAssessment:
    """Calculated prediction and advisory output for a physical location."""
    location: str
    timestamp: datetime
    current_headcount: int
    headcount_velocity: float  # Rate of change: people/sec
    headcount_acceleration: float  # Rate of acceleration: people/sec^2
    risk_level: RiskLevel
    recommended_action: str
