"""
Central Crowd Monitoring and Safety Predictive Analytics Engine.
Performs data validation, sanitization, time-series velocity/acceleration modeling,
and risk evaluations for public venues.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional

from .exceptions import ValidationError
from .models import CrowdTelemetry, RiskAssessment, RiskLevel

# Setup module-level logger
logger = logging.getLogger("crowd_safety.engine")


class DataValidator:
    """
    Validates and sanitizes raw JSON/dict payloads received from IoT sensor devices.
    Enforces schemas, validates time windows, and cleans data types.
    """

    MAX_CLOCK_SKEW_SECONDS = 60.0  # Allow up to 1 minute of forward clock skew

    @classmethod
    def validate_and_sanitize(cls, raw: Dict[str, Any]) -> CrowdTelemetry:
        """
        Validates the schema and values of the input payload and converts to a model.

        Args:
            raw: Dictionary representing the raw IoT sensor payload.

        Returns:
            A structured, type-safe and timezone-aware CrowdTelemetry object.

        Raises:
            ValidationError: If any validation checks fail (e.g. missing keys, wrong formats).
        """
        # 1. Schema Check: Ensure necessary keys are present
        required_keys = {"timestamp", "sensor_id", "location", "current_headcount"}
        missing_keys = required_keys - raw.keys()
        if missing_keys:
            raise ValidationError(f"Missing required fields in payload: {missing_keys}")

        # 2. Type & Value Check: Location
        location = raw.get("location")
        if not isinstance(location, str) or not location.strip():
            raise ValidationError("Field 'location' must be a non-empty string.")
        location = location.strip()

        # 3. Type & Value Check: Sensor ID
        sensor_id = raw.get("sensor_id")
        if not isinstance(sensor_id, str) or not sensor_id.strip():
            raise ValidationError("Field 'sensor_id' must be a non-empty string.")
        sensor_id = sensor_id.strip()

        # 4. Type & Value Check: Current Headcount
        raw_headcount = raw.get("current_headcount")
        try:
            headcount = int(raw_headcount)  # Explicitly cast to integer if string-represented
        except (ValueError, TypeError) as e:
            raise ValidationError(
                f"Field 'current_headcount' must be an integer, got: {type(raw_headcount).__name__} ({raw_headcount})"
            ) from e

        if headcount < 0:
            raise ValidationError(f"Invalid headcount: value cannot be negative ({headcount}).")

        # 5. Type & Value Check: Timestamp
        raw_ts = raw.get("timestamp")
        try:
            if isinstance(raw_ts, datetime):
                timestamp = raw_ts
            elif isinstance(raw_ts, (int, float)):
                timestamp = datetime.fromtimestamp(raw_ts, tz=timezone.utc)
            elif isinstance(raw_ts, str):
                # Parse standard ISO format datetime string
                timestamp = datetime.fromisoformat(raw_ts)
            else:
                raise ValueError("Unsupported timestamp representation type.")
        except Exception as e:
            raise ValidationError(f"Invalid or corrupted timestamp: {raw_ts}. Details: {str(e)}") from e

        # Ensure timestamp has timezone info; default to UTC if naive
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        # Reconstruct future timestamp threshold to capture rogue data
        now = datetime.now(timezone.utc)
        future_limit = now + timedelta(seconds=cls.MAX_CLOCK_SKEW_SECONDS)
        if timestamp > future_limit:
            raise ValidationError(
                f"Telemetry timestamp is in the future: {timestamp} (Server time is {now})."
            )

        return CrowdTelemetry(
            timestamp=timestamp,
            sensor_id=sensor_id,
            location=location,
            current_headcount=headcount,
        )


class CrowdMonitorEngine:
    """
    Central brain of the crowd safety system. Runs ingestion pipelines,
    aggregates historical metrics chronologically per location, and calculates
    real-time flow kinetics (velocity/acceleration) to predict stampedes or congestion.
    """

    def __init__(
        self,
        medium_threshold: int = 200,
        high_threshold: int = 500,
        critical_velocity: float = 8.0,       # people/sec increase
        critical_acceleration: float = 2.0,   # people/sec^2 change in velocity
        history_window_size: int = 50,
    ):
        """
        Initializes the monitor engine with safety thresholds.

        Args:
            medium_threshold: Crowd count that warrants Medium risk monitoring.
            high_threshold: Crowd count that warrants High risk alerting.
            critical_velocity: Headcount delta velocity of concern (people/sec).
            critical_acceleration: Escalation rate of concern (people/sec^2).
            history_window_size: Max number of history items preserved in memory per location.
        """
        self.medium_threshold = medium_threshold
        self.high_threshold = high_threshold
        self.critical_velocity = critical_velocity
        self.critical_acceleration = critical_acceleration
        self.history_window_size = history_window_size

        # In-memory history cache: Dict[location, List[CrowdTelemetry]]
        # Keeps lists of telemetry sorted by timestamp
        self._history: Dict[str, List[CrowdTelemetry]] = {}

    def ingest_reading(self, raw_reading: Dict[str, Any]) -> Optional[RiskAssessment]:
        """
        Cleans and ingests a raw IoT payload, performs kinematic calculus,
        and returns a detailed risk assessment.

        Args:
            raw_reading: Raw dict from IoT sensor metadata.

        Returns:
            RiskAssessment if data was validly ingested and analyzed, None otherwise.
        """
        try:
            telemetry = DataValidator.validate_and_sanitize(raw_reading)
        except ValidationError as val_err:
            logger.warning(
                "Ingestion failed: Telemetry dropped due to validation error: %s",
                val_err,
            )
            return None
        except Exception as err:
            logger.error(
                "Ingestion failed: Unexpected error during sanitization: %s",
                err,
                exc_info=True,
            )
            return None

        location = telemetry.location
        if location not in self._history:
            self._history[location] = []

        loc_history = self._history[location]

        # Insert telemetry into history and keep it sorted by timestamp
        # Sorting guarantees velocity/acceleration math is correct even with out-of-order networks
        loc_history.append(telemetry)
        loc_history.sort(key=lambda t: t.timestamp)

        # Cap memory buffer size to avoid memory leaks
        if len(loc_history) > self.history_window_size:
            loc_history.pop(0)

        # Compute kinetics (Velocity and Acceleration) based on the sorted history
        velocity, acceleration = self._calculate_kinetics(loc_history)

        # Evaluate risk level based on thresholds
        assessment = self._evaluate_risk(telemetry, velocity, acceleration)
        return assessment

    def get_history(self, location: str) -> List[CrowdTelemetry]:
        """Returns a copy of the sorted historical telemetry list for a location."""
        return list(self._history.get(location, []))

    def _calculate_kinetics(self, history: List[CrowdTelemetry]) -> tuple[float, float]:
        """
        Calculates the instantaneous rate of crowd change (velocity) and rate of
        acceleration based on current and past readings.

        Mathematical modeling:
        - Velocity V_n = (hc_n - hc_{n-1}) / (t_n - t_{n-1})
        - Acceleration A_n = (V_n - V_{n-1}) / (t_n - t_{n-1})

        Args:
            history: Chronologically sorted list of telemetry readings.

        Returns:
            A tuple of (velocity [people/sec], acceleration [people/sec^2]).
        """
        n = len(history)
        if n < 2:
            return 0.0, 0.0

        # Calculations between latest point (n-1) and previous point (n-2)
        latest = history[-1]
        prev = history[-2]

        dt1 = (latest.timestamp - prev.timestamp).total_seconds()
        if dt1 <= 0.0:
            # Reached here if timestamps are identical; safety fallback
            v_latest = 0.0
        else:
            v_latest = (latest.current_headcount - prev.current_headcount) / dt1

        if n < 3:
            return v_latest, 0.0

        # Need three points to compute acceleration: (n-1), (n-2), (n-3)
        prev_prev = history[-3]
        dt2 = (prev.timestamp - prev_prev.timestamp).total_seconds()

        if dt2 <= 0.0:
            v_prev = 0.0
        else:
            v_prev = (prev.current_headcount - prev_prev.current_headcount) / dt2

        # Acceleration is change in velocity divided by current time step dt1
        if dt1 <= 0.0:
            a_latest = 0.0
        else:
            a_latest = (v_latest - v_prev) / dt1

        return v_latest, a_latest

    def _evaluate_risk(
        self, telemetry: CrowdTelemetry, velocity: float, acceleration: float
    ) -> RiskAssessment:
        """
        Executes business rules logic to predict crowd stampedes and congestion.

        Args:
            telemetry: Current telemetry model.
            velocity: Calcuated headcount velocity (people/sec).
            acceleration: Calculated headcount acceleration (people/sec^2).

        Returns:
            Structured RiskAssessment.
        """
        hc = telemetry.current_headcount

        # Stampede Risk: HIGH
        # Triggered if absolute count exceeds High bounds OR
        # if the count is Medium phase and rising at critical velocity/acceleration speeds.
        is_high_headcount = hc >= self.high_threshold
        is_surging_dangerously = (
            hc >= self.medium_threshold
            and (velocity >= self.critical_velocity or acceleration >= self.critical_acceleration)
        )

        if is_high_headcount or is_surging_dangerously:
            risk_level = RiskLevel.HIGH
            reason = (
                "CRITICAL THRESHOLD REACHED. "
                f"Headcount: {hc} (Limit: {self.high_threshold}), "
                f"Velocity: {velocity:.2f} p/s (Limit: {self.critical_velocity:.2f}), "
                f"Accel: {acceleration:.2f} p/s² (Limit: {self.critical_acceleration:.2f})."
            )
            action = "CRITICAL ACTION REQUIRED: Deploy emergency crowd dispersion protocols, activate PA systems, open additional emergency gates."

        # Alert Warning: MEDIUM
        # Triggered if absolute count is in Medium band OR flow velocity is half the critical limit (surging).
        elif hc >= self.medium_threshold or velocity >= (self.critical_velocity * 0.5):
            risk_level = RiskLevel.MEDIUM
            reason = (
                "ELEVATED CROWD PRESSURE. "
                f"Headcount: {hc} (Limit: {self.medium_threshold}), "
                f"Velocity: {velocity:.2f} p/s."
            )
            action = "PREVENTATIVE ACTION WARNING: Station ground marshalling units, commence gate flow throttling, stop ticketing booths."

        # Healthy Operation: LOW
        else:
            risk_level = RiskLevel.LOW
            reason = "NORMAL CAPACITY STATUS."
            action = "NO ACTION: Continue ambient sensor scanning."

        # Log significant risk escalations
        if risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH):
            logger.warning(
                "Risk Event Detected at [%s]: Level=%s. Details: %s Recomendation: %s",
                telemetry.location,
                risk_level.value,
                reason,
                action,
            )

        return RiskAssessment(
            location=telemetry.location,
            timestamp=telemetry.timestamp,
            current_headcount=hc,
            headcount_velocity=velocity,
            headcount_acceleration=acceleration,
            risk_level=risk_level,
            recommended_action=action,
        )
