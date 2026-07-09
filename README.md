# IoT & AI-Based Crowd Safety and Risk Prediction System

A production-grade Python simulation backend demonstrating how IoT sensors coupled with real-time kinematic calculations (velocity, acceleration) can predict structural hazards, crowd stampedes, and dangerous congestions in large venues (e.g., stadiums, transport hubs, galleries).

Developed as a showcase codebase utilizing Object-Oriented Design (OOD), typed models, structured data validation, and real-time state machines.

---

## Technical Highlights
- **Object-Oriented Architecture**: Clean decoupling between physical edge nodes (`CrowdSensor`) and the centralized monitoring coordinator (`CrowdMonitorEngine`).
- **Data Validation & Cleaning**: Rejects corrupted hardware packets (negative headcounts, missing fields, future timestamps, and invalid data types) at the ingestion boundary.
- **Time-Series Kinetics**: Employs mathematical modeling of crowd flux (velocity and acceleration) to detect rapid spikes *before* headcount thresholds are breached.
- **Extensive Test Coverage**: Unit tests validating validation rules, mathematical accuracy, state transitions, and edge cases (e.g., zero densities and network out-of-order timings).
- **Interactive CLI Dashboard**: Runs a clock-tick simulation exhibiting active traffic zones, live surges, dropped frames, and safety alerts.

---

## Directory Structure

```
crowd_safety_system/
├── README.md                 # Project Overview, Setup, and Math Models
├── main.py                   # Main simulation runner with real-time CLI dashboard
├── crowd_system.log          # System execution audit log (auto-generated)
├── crowd_safety/             # Core System Package
│   ├── __init__.py           # Package interface exports
│   ├── models.py             # Strongly typed Dataclasses (Telemetry & Risk)
│   ├── sensor.py             # IoT Mock Sensor Simulator
│   ├── engine.py             # Ingestion, validation, & Risk Engine
│   └── exceptions.py         # Custom application-specific exceptions
└── tests/                    # Automated Test Suite
    ├── __init__.py
    └── test_safety_system.py # Comprehensive unit tests
```

---

## Kinematic Risk Modeling

A simple headcount threshold (e.g., "Alert if headcount > 500") is insufficient to prevent stampedes because it fails to capture the *speed* at which the demographic is building. This system uses rolling numerical calculation:

### 1. Velocity (Crowd Ingress Speed)
Calculated as the rate of headcount change between the latest reading at $t_n$ and the previous reading at $t_{n-1}$:
$$Velocity (V_n) = \frac{Headcount_n - Headcount_{n-1}}{t_n - t_{n-1}} \quad \text{[units: people / second]}$$

### 2. Acceleration (Crowd Surge Escalation)
Calculated as the rate of velocity change. Indicates if crowd ingress is speeding up exponentially:
$$Acceleration (A_n) = \frac{V_n - V_{n-1}}{t_n - t_{n-1}} \quad \text{[units: people / second²]}$$

### 3. Risk State Decision Boundary
- **LOW**: Normal baseline operations.
- **MEDIUM**: Triggers if absolute headcount exceeds `medium_threshold` OR velocity exceeds 50% of `critical_velocity`.
- **HIGH / STAMPEDE RISK**: Triggers if absolute headcount exceeds `high_threshold` OR if the headcount is elevated (above `medium_threshold`) and the crowd exhibits a critical surge (velocity $\ge$ `critical_velocity` OR acceleration $\ge$ `critical_acceleration`).

---

## Ingest Validation Integrity

Data validator (`DataValidator`) acts as an ingestion firewall:
1. **Schema Check**: Ensures all keys (`timestamp`, `sensor_id`, `location`, `current_headcount`) exist.
2. **Type Coercion**: Casts raw numbers inside string payloads, validating clean numerical conversion.
3. **Domain Constraints**: Rejects negative values ($headcount < 0$).
4. **Time Gate**: Disallows forward-slanted telemetry timestamps beyond 60s of server clock execution.
5. **Noisy Strings**: Disallows whitespace-only or empty location and sensor identifiers.

Failed ingestions log detailed warning logs into `crowd_system.log` and are safely ignored by the engine without interrupting execution.

---

## Installation & Running

### Prerequisites
- Python 3.8+ (No external dependencies required - standard library only).

### Running the Live Simulation
The simulation initiates mock sensors (e.g., Concert Plaza, North Gate) reporting telemetry. Ingress events are programmed to trigger surges at specific steps, illustrating high-risk transitions.

```bash
python main.py
```

### Running the Automated Tests
Run the test suite using Python's standard `unittest` framework:

```bash
python -m unittest tests/test_safety_system.py
```
or for verbose details:
```bash
python -m unittest -v tests/test_safety_system.py
```
