
import sqlite3
from datetime import datetime

DB_NAME = "motor_telemetry.db"


def get_connection():
    return sqlite3.connect(DB_NAME)


def get_motor_list(conn):
    return conn.execute("""
        SELECT DISTINCT motor_id
        FROM telemetry
        ORDER BY motor_id
    """).fetchall()


def get_telemetry_summary(conn, motor_id):
    return conn.execute("""
        SELECT
            COUNT(*),
            MIN(timestamp),
            MAX(timestamp)
        FROM telemetry
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()


def get_state_distribution(conn, motor_id):
    return conn.execute("""
        SELECT state, COUNT(*)
        FROM telemetry
        WHERE motor_id = ?
        GROUP BY state
        ORDER BY state
    """, (motor_id,)).fetchall()


def get_event_summary(conn, motor_id):
    return conn.execute("""
        SELECT
            COUNT(*),
            SUM(CASE WHEN current_state = 'WARNING' THEN 1 ELSE 0 END),
            SUM(CASE WHEN current_state = 'CRITICAL' THEN 1 ELSE 0 END),
            SUM(CASE WHEN current_state = 'RECOVERY' THEN 1 ELSE 0 END),
            SUM(CASE WHEN current_state = 'NORMAL' THEN 1 ELSE 0 END)
        FROM motor_events
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()


def get_latest_state(conn, motor_id):
    return conn.execute("""
        SELECT current_state, updated_at
        FROM motor_state
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()


def get_sensor_statistics(conn, motor_id):
    return conn.execute("""
        SELECT
            AVG(vibration),
            MIN(vibration),
            MAX(vibration),
            AVG(temperature),
            MIN(temperature),
            MAX(temperature),
            AVG(vibration_rms),
            MAX(vibration_peak)
        FROM telemetry
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()


def get_recent_samples(conn, motor_id, limit=40):
    return conn.execute("""
        SELECT vibration, temperature, state
        FROM telemetry
        WHERE motor_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (motor_id, limit)).fetchall()


def calculate_observation_duration(first_seen, last_seen):
    if not first_seen or not last_seen:
        return "N/A"

    start = datetime.fromisoformat(first_seen)
    end = datetime.fromisoformat(last_seen)

    seconds = max(0, (end - start).total_seconds())

    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    remaining = int(seconds % 60)

    return f"{hours}h {minutes}m {remaining}s"


def calculate_trend(samples):
    if len(samples) < 40:
        return "INSUFFICIENT DATA"

    # Samples arrive newest first.
    # First 20 = latest; next 20 = previous.
    latest = samples[:20]
    previous = samples[20:40]

    latest_vibration = sum(x[0] for x in latest) / 20
    previous_vibration = sum(x[0] for x in previous) / 20

    latest_temperature = sum(x[1] for x in latest) / 20
    previous_temperature = sum(x[1] for x in previous) / 20

    vibration_change = latest_vibration - previous_vibration
    temperature_change = latest_temperature - previous_temperature

    if vibration_change > 0.5 or temperature_change > 3:
        return "DETERIORATING"

    if vibration_change < -0.5 or temperature_change < -3:
        return "IMPROVING"

    return "STABLE"


def calculate_health_score(distribution, total):
    if total == 0:
        return 0

    counts = dict(distribution)

    normal = counts.get("NORMAL", 0)
    warning = counts.get("WARNING", 0)
    critical = counts.get("CRITICAL", 0)
    recovery = counts.get("RECOVERY", 0)

    # Analytical score based on historical state distribution.
    # This is not a safety decision or failure probability.
    score = (
        normal * 100 +
        recovery * 70 +
        warning * 40 +
        critical * 0
    ) / total

    return round(score, 1)


def generate_report(motor_id):
    conn = get_connection()

    print("\n========================================")
    print("       MOTOR HEALTH ANALYTICS")
    print("========================================")

    summary = get_telemetry_summary(conn, motor_id)

    if not summary or summary[0] == 0:
        print("No telemetry found.")
        conn.close()
        return

    total, first_seen, last_seen = summary

    print("\nMotor ID:", motor_id)
    print("Total telemetry records:", total)
    print("First recorded:", first_seen)
    print("Last recorded:", last_seen)

    print(
        "Observation duration:",
        calculate_observation_duration(first_seen, last_seen)
    )

    distribution = get_state_distribution(conn, motor_id)

    print("\n---------- STATE DISTRIBUTION ----------")

    for state, count in distribution:
        print(
            f"{state:10}: {count:5} "
            f"({count / total * 100:.1f}%)"
        )

    events = get_event_summary(conn, motor_id)

    print("\n---------- EVENT HISTORY ----------")
    print("Total transitions:", events[0] or 0)
    print("Entered WARNING:", events[1] or 0)
    print("Entered CRITICAL:", events[2] or 0)
    print("Entered RECOVERY:", events[3] or 0)
    print("Entered NORMAL:", events[4] or 0)

    stats = get_sensor_statistics(conn, motor_id)

    print("\n---------- SENSOR STATISTICS ----------")
    print(f"Average vibration: {stats[0]:.2f} mm/s")
    print(f"Minimum vibration: {stats[1]:.2f} mm/s")
    print(f"Maximum vibration: {stats[2]:.2f} mm/s")

    print(f"Average temperature: {stats[3]:.2f} C")
    print(f"Minimum temperature: {stats[4]:.2f} C")
    print(f"Maximum temperature: {stats[5]:.2f} C")

    print(f"Average vibration RMS: {stats[6]:.2f} mm/s")
    print(f"Maximum vibration peak: {stats[7]:.2f} mm/s")

    samples = get_recent_samples(conn, motor_id)

    print("\n---------- RECENT HEALTH TREND ----------")
    trend = calculate_trend(samples)
    print("Trend:", trend)

    print("\n---------- ANALYTICAL HEALTH SCORE ----------")
    score = calculate_health_score(distribution, total)

    print(f"Health score: {score}/100")

    if score >= 80:
        print("Historical indicator: GOOD")
    elif score >= 60:
        print("Historical indicator: MODERATE")
    else:
        print("Historical indicator: POOR")

    print("\n---------- CURRENT MOTOR STATE ----------")

    latest = get_latest_state(conn, motor_id)

    if latest:
        print("Current state:", latest[0])
        print("Last state update:", latest[1])
    else:
        print("No current state available")

    print("\n========================================")
    print("Note: Health score is an analytical indicator,")
    print("not a failure probability or safety decision.")
    print("========================================")

    conn.close()


def main():
    conn = get_connection()
    motors = get_motor_list(conn)
    conn.close()

    if not motors:
        print("No motor telemetry available.")
        return

    print("\nAvailable Motors:")

    for index, motor in enumerate(motors, start=1):
        print(f"{index}. {motor[0]}")

    try:
        choice = int(input("\nSelect motor number: "))

        if choice < 1 or choice > len(motors):
            print("Invalid selection.")
            return

        generate_report(motors[choice - 1][0])

    except ValueError:
        print("Please enter a valid number.")


if __name__ == "__main__":
    main()
