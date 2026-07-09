"""
Custom exception classes for the IoT & AI Crowd Safety and Risk Prediction System.
Allows fine-grained error catching across the ingestion and simulation pipeline.
"""

class CrowdSafetyError(Exception):
    """Base exception for all crowd safety domain errors."""
    pass


class ValidationError(CrowdSafetyError):
    """Raised when incoming IoT sensor data fails validation or schema checks."""
    pass


class SensorFaultError(CrowdSafetyError):
    """Raised when an IoT sensor simulator encounters an unrecoverable state."""
    pass
