
import sqlite3
import json

DB_NAME = "motor_telemetry.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# Tool 1: Get latest motor status
def get_motor_status(motor_id):

    conn = get_connection()

    row = conn.execute("""
        SELECT motor_id, current_state, updated_at
        FROM motor_state
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()

    conn.close()

    if row is None:
        return {"error": "Motor not found"}

    return dict(row)


# Tool 2: Get recent sensor readings
def get_recent_telemetry(motor_id, limit=10):

    limit = max(1, min(int(limit), 100))

    conn = get_connection()

    rows = conn.execute("""
        SELECT
            timestamp,
            sample,
            vibration,
            temperature,
            vibration_average,
            vibration_rms,
            vibration_peak,
            temperature_average,
            state
        FROM telemetry
        WHERE motor_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (motor_id, limit)).fetchall()

    conn.close()

    return [dict(row) for row in rows]


# Tool 3: Get motor fault events
def get_fault_events(motor_id, limit=20):

    limit = max(1, min(int(limit), 100))

    conn = get_connection()

    rows = conn.execute("""
        SELECT
            timestamp,
            previous_state,
            current_state,
            sample,
            vibration,
            temperature
        FROM motor_events
        WHERE motor_id = ?
          AND current_state IN ('WARNING', 'CRITICAL')
        ORDER BY id DESC
        LIMIT ?
    """, (motor_id, limit)).fetchall()

    conn.close()

    return [dict(row) for row in rows]


# Tool 4: Get historical analytics
def get_motor_analytics(motor_id):

    conn = get_connection()

    summary = conn.execute("""
        SELECT
            COUNT(*) AS total_records,
            AVG(vibration) AS average_vibration,
            MAX(vibration) AS maximum_vibration,
            AVG(temperature) AS average_temperature,
            MAX(temperature) AS maximum_temperature,
            AVG(vibration_rms) AS average_rms,
            MAX(vibration_peak) AS maximum_peak
        FROM telemetry
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()

    states = conn.execute("""
        SELECT state, COUNT(*) AS count
        FROM telemetry
        WHERE motor_id = ?
        GROUP BY state
    """, (motor_id,)).fetchall()

    events = conn.execute("""
        SELECT COUNT(*) AS total_transitions
        FROM motor_events
        WHERE motor_id = ?
    """, (motor_id,)).fetchone()

    conn.close()

    if summary["total_records"] == 0:
        return {"error": "No telemetry available"}

    return {
        "motor_id": motor_id,
        "telemetry": dict(summary),
        "state_distribution": {
            row["state"]: row["count"] for row in states
        },
        "total_transitions": events["total_transitions"]
    }


# Tool 5: Compare recent and previous sensor readings
def get_motor_trend(motor_id, window=20):

    window = max(2, min(int(window), 100))

    conn = get_connection()

    rows = conn.execute("""
        SELECT vibration, temperature
        FROM telemetry
        WHERE motor_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (motor_id, window * 2)).fetchall()

    conn.close()

    if len(rows) < window * 2:
        return {"error": "Insufficient historical samples"}

    latest = rows[:window]
    previous = rows[window:window * 2]

    latest_vibration = sum(r["vibration"] for r in latest) / window
    previous_vibration = sum(r["vibration"] for r in previous) / window

    latest_temperature = sum(r["temperature"] for r in latest) / window
    previous_temperature = sum(r["temperature"] for r in previous) / window

    return {
        "motor_id": motor_id,
        "window_size": window,
        "latest_average_vibration": round(latest_vibration, 3),
        "previous_average_vibration": round(previous_vibration, 3),
        "vibration_change": round(
            latest_vibration - previous_vibration, 3
        ),
        "latest_average_temperature": round(latest_temperature, 3),
        "previous_average_temperature": round(previous_temperature, 3),
        "temperature_change": round(
            latest_temperature - previous_temperature, 3
        )
    }


# Local testing interface
def main():

    motor_id = input("Enter Motor ID (e.g. Motor-01): ").strip()

    if not motor_id:
        print("Motor ID cannot be empty.")
        return

    tools = {
        "1": ("Motor Status", lambda: get_motor_status(motor_id)),
        "2": ("Recent Telemetry", lambda: get_recent_telemetry(motor_id)),
        "3": ("Fault Events", lambda: get_fault_events(motor_id)),
        "4": ("Motor Analytics", lambda: get_motor_analytics(motor_id)),
        "5": ("Motor Trend", lambda: get_motor_trend(motor_id))
    }

    while True:

        print("\n========== MOTOR AI DATA TOOLS ==========")
        for key, (name, _) in tools.items():
            print(f"{key}. {name}")

        print("0. Exit")

        choice = input("\nSelect tool: ").strip()

        if choice == "0":
            break

        if choice not in tools:
            print("Invalid selection.")
            continue

        name, function = tools[choice]

        print(f"\n========== {name.upper()} ==========")
        print(json.dumps(function(), indent=4, default=str))
        print("=========================================")


if __name__ == "__main__":
    main()
