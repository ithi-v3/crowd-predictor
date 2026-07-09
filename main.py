"""
IoT & AI-Based Crowd Safety and Risk Prediction System - Simulation Runner.
Acts as the entry point showcasing real-time data ingestion, cleaning, and hazard forecasting.
"""
import logging
import time
from datetime import datetime, timezone
import random

from crowd_safety.sensor import CrowdSensor
from crowd_safety.engine import CrowdMonitorEngine
from crowd_safety.models import RiskLevel

# Setup File Logging for Audit Trail (crucial for resume proof of design)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("crowd_system.log", mode="w"),
        # We redirect warnings/errors to file only to keep console dashboard layout clean
    ]
)
logger = logging.getLogger("crowd_simulation")

# ANSI Color Codes for beautiful CLI experience
CLR_RESET = "\033[0m"
CLR_GREEN = "\033[92m"
CLR_YELLOW = "\033[93m"
CLR_RED = "\033[91m"
CLR_BLUE = "\033[94m"
CLR_CYAN = "\033[96m"
CLR_BOLD = "\033[1m"


def get_risk_color(level: RiskLevel) -> str:
    """Returns the ANSI color string corresponding to a RiskLevel."""
    if level == RiskLevel.LOW:
        return CLR_GREEN
    elif level == RiskLevel.MEDIUM:
        return CLR_YELLOW
    elif level == RiskLevel.HIGH:
        return CLR_RED
    return CLR_RESET


def run_simulation(ticks: int = 25):
    """
    Kicks off a multi-tick event simulation involving multiple zones,
    sudden entry surges, and sensor telemetry corruptions.
    """
    print(f"{CLR_BLUE}{CLR_BOLD}=" * 80)
    print("  IoT & AI-Based Crowd Safety and Risk Prediction System Simulation")
    print(f"=" * 80 + CLR_RESET)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("Logging validations and risk changes to: 'crowd_system.log'\n")

    # Initialize Engine: customized safety thresholds
    engine = CrowdMonitorEngine(
        medium_threshold=150,     # Medium warning threshold
        high_threshold=400,       # High safety risk threshold
        critical_velocity=10.0,   # 10 people/sec surge rate
        critical_acceleration=2.5 # 2.5 people/sec^2 speed-up rate
    )

    # Initialize Sensors for 3 physical zones
    sensors = [
        CrowdSensor(sensor_id="SEN_NORTH_01", location="North Entrance Gate", base_headcount=45, volatility=4),
        CrowdSensor(sensor_id="SEN_SOUTH_02", location="South Entrance Gate", base_headcount=30, volatility=3),
        CrowdSensor(sensor_id="SEN_MAIN_CONC", location="Main Concert Plaza", base_headcount=120, volatility=10),
    ]

    print(f"{CLR_CYAN}Current Configuration:{CLR_RESET}")
    print(f" - Medium Headcount Warning Threshold : {engine.medium_threshold} people")
    print(f" - High Headcount Alarm Threshold     : {engine.high_threshold} people")
    print(f" - Critical Velocity Trigger (Surge)   : {engine.critical_velocity} people/sec")
    print(f" - Critical Acceleration Trigger       : {engine.critical_acceleration} people/sec²")
    print("\nStarting execution ticks...\n")

    # Table Header for the real-time visualization
    header = f"{'Tick':<5} | {'Location':<20} | {'Count':<5} | {'Velocity':<10} | {'Accel':<10} | {'Risk Level':<12} | {'Action Advisory'}"
    print(CLR_BOLD + header)
    print("-" * 110 + CLR_RESET)

    for tick in range(1, ticks + 1):
        # Trigger events at specific timeline checkpoints to simulate live patterns
        if tick == 6:
            # Simulate a massive crowd surge at North Entrance (e.g. gates open)
            print(f"\n{CLR_YELLOW}[EVENT] North Entrance Gate opens. Sudden surge in crowd flow initiated!{CLR_RESET}")
            sensors[0].set_surge(18)  # Set positive growth bias per tick
        elif tick == 12:
            # Simulate event conclusion / panic at Main Concert Plaza
            print(f"\n{CLR_YELLOW}[EVENT] Event ends at Concert Plaza. Dispersal starts. Surge at Plaza.{CLR_RESET}")
            sensors[2].set_surge(35)
        elif tick == 18:
            # Relieve surge pressure
            print(f"\n{CLR_GREEN}[EVENT] Surges normalizing. Flow control active.{CLR_RESET}")
            sensors[0].set_surge(0)
            sensors[2].set_surge(-25)

        for sensor in sensors:
            # 1. Randomly decide to inject telemetry corruption (10% chance)
            corrupt = (random.random() < 0.10)

            # 2. Generate simulated reading
            raw_reading = sensor.generate_reading(corrupt=corrupt)

            if corrupt:
                # Log corrupted payload injection for visualization
                print(f"{tick:<5} | {CLR_RED}{sensor.location:<20} | CORRUPT | DATA CORRUPTED (Simulated IoT Node Drop - Logged){CLR_RESET}")
                # Send to engine (which validates, rejects, and logs internally)
                engine.ingest_reading(raw_reading)
                continue

            # 3. Ingest reading and fetch assessment
            assessment = engine.ingest_reading(raw_reading)

            if assessment:
                color = get_risk_color(assessment.risk_level)
                v_str = f"{assessment.headcount_velocity:+.1f} p/s"
                a_str = f"{assessment.headcount_acceleration:+.1f} p/s²"
                risk_str = f"{color}{assessment.risk_level.value:<12}{CLR_RESET}"

                # Trim recommendation to fit console window neatly
                rec_trimmed = assessment.recommended_action
                if len(rec_trimmed) > 42:
                    rec_trimmed = rec_trimmed[:40] + "..."

                row = f"{tick:<5} | {assessment.location:<20} | {assessment.current_headcount:<5} | {v_str:<10} | {a_str:<10} | {risk_str} | {rec_trimmed}"
                print(row)

        # Wait briefly between ticks to simulate a real-time monitor feed
        time.sleep(0.4)

    print(f"\n{CLR_BLUE}{CLR_BOLD}=" * 80)
    print("Simulation Complete. Review 'crowd_system.log' to verify all validator alerts.")
    print("=" * 80 + CLR_RESET)


if __name__ == "__main__":
    # Ensure random numbers are reproducible for clean demonstrations if required,
    # or just run dynamically. We'll run dynamically with a fixed seed initialization
    # so the demo reliably generates a variety of risks/alerts.
    random.seed(42)
    run_simulation()
