
import json
import math
import sqlite3
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "embedded-agent/#"
DB_NAME = "motor_telemetry.db"

VALID_STATES = {"NORMAL", "WARNING", "CRITICAL", "RECOVERY"}


def get_timestamp():
    return datetime.now(timezone.utc).isoformat()


def initialize_database():
    conn = sqlite3.connect(DB_NAME)

    # Existing telemetry table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            motor_id TEXT NOT NULL,
            vibration REAL NOT NULL,
            temperature REAL NOT NULL,
            state TEXT NOT NULL,
            mqtt_topic TEXT NOT NULL
        )
    """)

    # Add extended telemetry fields if missing
    existing_columns = {
        row[1] for row in conn.execute(
            "PRAGMA table_info(telemetry)"
        )
    }

    new_columns = {
        "sample": "INTEGER",
        "uptime_ms": "INTEGER",
        "vibration_average": "REAL",
        "vibration_rms": "REAL",
        "vibration_peak": "REAL",
        "temperature_average": "REAL"
    }

    for column, column_type in new_columns.items():
        if column not in existing_columns:
            conn.execute(
                f"ALTER TABLE telemetry ADD COLUMN {column} {column_type}"
            )
            print(f"Database upgraded: added {column}")

    # Current known state of each motor.
    # This table starts empty: old telemetry is NOT imported.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS motor_state (
            motor_id TEXT PRIMARY KEY,
            current_state TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    # Only new state transitions are recorded here.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS motor_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            motor_id TEXT NOT NULL,
            previous_state TEXT NOT NULL,
            current_state TEXT NOT NULL,
            sample INTEGER,
            vibration REAL,
            temperature REAL,
            mqtt_topic TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def validate_telemetry(data):

    if not isinstance(data, dict):
        raise ValueError("JSON payload must be an object")

    required = [
        "motor_id",
        "vibration",
        "temperature",
        "state"
    ]

    for field in required:
        if field not in data:
            raise ValueError(f"Missing field: {field}")

    if not isinstance(data["motor_id"], str) or not data["motor_id"].strip():
        raise ValueError("Invalid motor_id")

    if data["state"] not in VALID_STATES:
        raise ValueError("Invalid motor state")

    numeric_fields = [
        "vibration",
        "temperature",
        "vibration_average",
        "vibration_rms",
        "vibration_peak",
        "temperature_average"
    ]

    for field in numeric_fields:
        if field in data:
            value = data[field]

            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{field} must be numeric")

            if not math.isfinite(value):
                raise ValueError(f"{field} must be finite")

    for field in [
        "vibration",
        "vibration_average",
        "vibration_rms",
        "vibration_peak"
    ]:
        if field in data and data[field] < 0:
            raise ValueError(f"{field} cannot be negative")

    for field in ["sample", "uptime_ms"]:
        if field in data:
            value = data[field]

            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{field} must be an integer")

            if value < 0:
                raise ValueError(f"{field} cannot be negative")


def save_telemetry_and_detect_event(data, topic):

    timestamp = get_timestamp()
    motor_id = data["motor_id"]
    current_state = data["state"]

    conn = sqlite3.connect(DB_NAME)

    try:
        # Save telemetry
        conn.execute("""
            INSERT INTO telemetry (
                timestamp,
                motor_id,
                vibration,
                temperature,
                state,
                mqtt_topic,
                sample,
                uptime_ms,
                vibration_average,
                vibration_rms,
                vibration_peak,
                temperature_average
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            timestamp,
            motor_id,
            data["vibration"],
            data["temperature"],
            current_state,
            topic,
            data.get("sample"),
            data.get("uptime_ms"),
            data.get("vibration_average"),
            data.get("vibration_rms"),
            data.get("vibration_peak"),
            data.get("temperature_average")
        ))

        # Find the last known state of this motor
        row = conn.execute("""
            SELECT current_state
            FROM motor_state
            WHERE motor_id = ?
        """, (motor_id,)).fetchone()

        event = None

        if row is None:
            # First new message: establish baseline.
            # Do not create an event.
            conn.execute("""
                INSERT INTO motor_state (
                    motor_id, current_state, updated_at
                )
                VALUES (?, ?, ?)
            """, (motor_id, current_state, timestamp))

            print(
                f"[STATE BASELINE] {motor_id}: {current_state}"
            )

        else:
            previous_state = row[0]

            if previous_state != current_state:

                # Record the state transition
                conn.execute("""
                    INSERT INTO motor_events (
                        timestamp,
                        motor_id,
                        previous_state,
                        current_state,
                        sample,
                        vibration,
                        temperature,
                        mqtt_topic
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    timestamp,
                    motor_id,
                    previous_state,
                    current_state,
                    data.get("sample"),
                    data["vibration"],
                    data["temperature"],
                    topic
                ))

                event = {
                    "motor_id": motor_id,
                    "previous_state": previous_state,
                    "current_state": current_state,
                    "sample": data.get("sample"),
                    "vibration": data["vibration"],
                    "temperature": data["temperature"]
                }

                # Update the latest known state
                conn.execute("""
                    UPDATE motor_state
                    SET current_state = ?, updated_at = ?
                    WHERE motor_id = ?
                """, (current_state, timestamp, motor_id))

            # If state is unchanged, no event is created.

        conn.commit()
        return event

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def on_connect(client, userdata, flags, reason_code, properties):

    print("Connected to MQTT Broker:", reason_code)

    if reason_code == 0:
        client.subscribe(TOPIC)
        print("Subscribed to:", TOPIC)


def on_message(client, userdata, message):

    try:
        payload = message.payload.decode("utf-8")
        data = json.loads(payload)

        validate_telemetry(data)

        event = save_telemetry_and_detect_event(
            data, message.topic
        )

        print("\n========== MOTOR TELEMETRY ==========")
        print("Motor ID:            ", data["motor_id"])
        print("Sample:              ", data.get("sample", "N/A"))
        print("Raw Vibration:       ", f'{data["vibration"]:.2f} mm/s')
        print("Raw Temperature:     ", f'{data["temperature"]:.2f} C')
        print("Vibration Average:   ", data.get("vibration_average", "N/A"))
        print("Vibration RMS:       ", data.get("vibration_rms", "N/A"))
        print("Vibration Peak:      ", data.get("vibration_peak", "N/A"))
        print("Temperature Average: ", data.get("temperature_average", "N/A"))
        print("Motor Health:        ", data["state"])
        print("Database:             Saved")
        print("=====================================")

        if event:
            print("\n========== STATE TRANSITION EVENT ==========")
            print(
                f'{event["motor_id"]}: '
                f'{event["previous_state"]} -> '
                f'{event["current_state"]}'
            )
            print("Sample:      ", event["sample"])
            print("Vibration:   ", event["vibration"])
            print("Temperature: ", event["temperature"])
            print("Event saved to motor_events table")
            print("============================================")

    except (UnicodeDecodeError, json.JSONDecodeError,
            ValueError, TypeError) as error:

        print("\n[INVALID TELEMETRY]", error)


initialize_database()

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="embedded-ai-gateway"
)

client.on_connect = on_connect
client.on_message = on_message

print("Starting Embedded AI Edge Gateway...")
print("Database initialized:", DB_NAME)

client.connect(BROKER, PORT, 60)
client.loop_forever()
