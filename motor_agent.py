
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
import time
from datetime import datetime, timezone
import math
import sqlite3
import json

# Always use the project folder for .env and SQLite
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(
    PROJECT_DIR,
    "motor_telemetry.db"
)
os.chdir(PROJECT_DIR)

load_dotenv(os.path.join(PROJECT_DIR, ".env"))

from motor_tools import (
    get_motor_status,
    get_recent_telemetry,
    get_fault_events,
    get_motor_analytics,
    get_motor_trend
)

MODEL_NAME = "gemini-3.8-flash"


# Selected motor for this agent session
selected_motor_id = ""


VALID_STATES = {"NORMAL", "WARNING", "CRITICAL", "RECOVERY"}


def is_valid_number(value):
    """Accept finite integers/floats, but reject booleans and NaN/Infinity."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def validate_tool_result(tool_name, result):

    # Tool execution errors
    if isinstance(result, dict) and "error" in result:
        return False, result["error"]

    # 1. Motor status
    if tool_name == "get_motor_status":

        if not isinstance(result, dict):
            return False, "Motor status must be a dictionary."

        required = ["motor_id", "current_state", "updated_at"]

        for field in required:
            if field not in result or result[field] is None:
                return False, f"Missing status field: {field}"

        if result["current_state"] not in VALID_STATES:
            return False, "Invalid motor state."

        if not isinstance(result["motor_id"], str):
            return False, "Invalid motor ID."

        if not isinstance(result["updated_at"], str):
            return False, "Invalid update timestamp."

    # 2. Recent telemetry
    elif tool_name == "get_recent_telemetry":

        if not isinstance(result, list):
            return False, "Recent telemetry must be a list."

        required = [
            "timestamp",
            "sample",
            "vibration",
            "temperature",
            "vibration_average",
            "vibration_rms",
            "vibration_peak",
            "temperature_average",
            "state"
        ]

        for index, record in enumerate(result):

            if not isinstance(record, dict):
                return False, f"Telemetry record {index} is invalid."

            for field in required:
                if field not in record or record[field] is None:
                    return False, (
                        f"Telemetry record {index} missing field: {field}"
                    )

            if not isinstance(record["timestamp"], str):
                return False, f"Invalid timestamp in record {index}."

            if record["state"] not in VALID_STATES:
                return False, f"Invalid state in record {index}."

            for field in [
                "sample",
                "vibration",
                "temperature",
                "vibration_average",
                "vibration_rms",
                "vibration_peak",
                "temperature_average"
            ]:
                if not is_valid_number(record[field]):
                    return False, (
                        f"Invalid numeric field {field} in record {index}."
                    )

    # 3. Fault events
    elif tool_name == "get_fault_events":

        if not isinstance(result, list):
            return False, "Fault events must be a list."

        required = [
            "timestamp",
            "previous_state",
            "current_state",
            "sample",
            "vibration",
            "temperature"
        ]

        for index, event in enumerate(result):

            if not isinstance(event, dict):
                return False, f"Fault event {index} is invalid."

            for field in required:
                if field not in event or event[field] is None:
                    return False, (
                        f"Fault event {index} missing field: {field}"
                    )

            if event["current_state"] not in {"WARNING", "CRITICAL"}:
                return False, f"Invalid fault state in event {index}."

            if event["previous_state"] not in VALID_STATES:
                return False, f"Invalid previous state in event {index}."

            if not isinstance(event["timestamp"], str):
                return False, f"Invalid event timestamp in event {index}."

            for field in ["sample", "vibration", "temperature"]:
                if not is_valid_number(event[field]):
                    return False, (
                        f"Invalid numeric field {field} in event {index}."
                    )

    # 4. Historical analytics
    elif tool_name == "get_motor_analytics":

        if not isinstance(result, dict):
            return False, "Analytics result must be a dictionary."

        required = [
            "motor_id",
            "telemetry",
            "state_distribution",
            "total_transitions"
        ]

        for field in required:
            if field not in result:
                return False, f"Missing analytics field: {field}"

        telemetry = result["telemetry"]

        if not isinstance(telemetry, dict):
            return False, "Invalid telemetry summary."

        numeric_fields = [
            "total_records",
            "average_vibration",
            "maximum_vibration",
            "average_temperature",
            "maximum_temperature",
            "average_rms",
            "maximum_peak"
        ]

        for field in numeric_fields:
            if field not in telemetry:
                return False, f"Missing analytics metric: {field}"

            if not is_valid_number(telemetry[field]):
                return False, f"Invalid analytics metric: {field}"

        if telemetry["total_records"] <= 0:
            return False, "No valid telemetry records."

        distribution = result["state_distribution"]

        if not isinstance(distribution, dict):
            return False, "Invalid state distribution."

        for state, count in distribution.items():
            if state not in VALID_STATES:
                return False, f"Invalid state in distribution: {state}"

            if (
                not isinstance(count, int)
                or isinstance(count, bool)
                or count < 0
            ):
                return False, f"Invalid count for state: {state}"

        if not is_valid_number(result["total_transitions"]):
            return False, "Invalid total transition count."

        if result["total_transitions"] < 0:
            return False, "Negative transition count."

    # 5. Motor trend
    elif tool_name == "get_motor_trend":

        if not isinstance(result, dict):
            return False, "Trend result must be a dictionary."

        required = [
            "motor_id",
            "window_size",
            "latest_average_vibration",
            "previous_average_vibration",
            "vibration_change",
            "latest_average_temperature",
            "previous_average_temperature",
            "temperature_change"
        ]

        for field in required:
            if field not in result:
                return False, f"Missing trend field: {field}"

        if (
            not isinstance(result["window_size"], int)
            or isinstance(result["window_size"], bool)
            or result["window_size"] < 2
        ):
            return False, "Invalid trend window size."

        for field in required[2:]:
            if not is_valid_number(result[field]):
                return False, f"Invalid trend metric: {field}"

    else:
        return False, f"Unknown tool: {tool_name}"

    return True, None

def log_tool_execution(tool_name, arguments, start_time, result):
    duration = time.time() - start_time

    print("\n========== AGENT TOOL EXECUTION ==========")
    print("Timestamp:", datetime.now(timezone.utc).isoformat())
    print("Tool:", tool_name)
    print("Arguments:", arguments)
    print("Execution time:", round(duration, 3), "seconds")

    if isinstance(result, dict):
        if "error" in result:
            print("Result: ERROR")
            print("Details:", result["error"])
        else:
            print("Result: SUCCESS")
            print("Returned fields:", list(result.keys()))

    elif isinstance(result, list):
        print("Result: SUCCESS")
        print("Records returned:", len(result))

    print("==========================================")



def execute_logged_tool(
    tool_name,
    function,
    *args,
    motor_id=None
):

    import sqlite3
    import json

    start_time = time.time()
    timestamp = datetime.now(timezone.utc).isoformat()

    status = "SUCCESS"
    error_message = None
    result = None

    # Use explicit motor ID for API requests.
    # Retain the global ID for existing terminal operation.
    active_motor_id = motor_id or selected_motor_id

    print(f"\n[AGENT] Requesting tool: {tool_name}")
    print("[AGENT] Motor:", active_motor_id)
    print("[AGENT] Arguments:", args)

    try:
        result = function(*args)

        is_valid, validation_error = validate_tool_result(
            tool_name,
            result
        )

        if not is_valid:
            status = "ERROR"
            error_message = validation_error

            result = {
                "error": error_message,
                "tool": tool_name
            }

    except Exception as error:

        status = "ERROR"
        error_message = str(error)

        result = {
            "error": error_message,
            "tool": tool_name
        }

    duration = time.time() - start_time

    try:
        with sqlite3.connect(DATABASE_PATH) as conn:

            conn.execute("""
                INSERT INTO agent_tool_logs (
                    timestamp,
                    motor_id,
                    tool_name,
                    arguments,
                    execution_time,
                    status,
                    error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                timestamp,
                active_motor_id,
                tool_name,
                json.dumps(args),
                duration,
                status,
                error_message
            ))

    except Exception as audit_error:
        print("[AUDIT ERROR] Could not save execution log:", audit_error)

    print("\n========== AGENT TOOL EXECUTION ==========")
    print("Tool:", tool_name)
    print("Execution time:", round(duration, 3), "seconds")
    print("Status:", status)

    if error_message:
        print("Error:", error_message)

    elif isinstance(result, dict):
        print("Returned fields:", list(result.keys()))

    elif isinstance(result, list):
        print("Records returned:", len(result))

    if status == "SUCCESS":
        print("[VALIDATION] Tool result passed.")
    else:
        print("[VALIDATION] Tool result rejected.")

    print("[AUDIT] Execution logging attempted.")
    print("==========================================")

    return result


def initialize_agent_audit():

    import sqlite3

    conn = sqlite3.connect("motor_telemetry.db")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS agent_tool_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            motor_id TEXT NOT NULL,
            tool_name TEXT NOT NULL,
            arguments TEXT,
            execution_time REAL,
            status TEXT NOT NULL,
            error_message TEXT
        )
    """)

    conn.commit()
    conn.close()

    print("[AUDIT] Agent audit table initialized.")


def tool_get_motor_status(motor_id: str = None) -> dict:
    """Get the latest state of the selected motor."""
    active_motor_id = motor_id or selected_motor_id

    return execute_logged_tool(
        "get_motor_status",
        get_motor_status,
        active_motor_id,
        motor_id=active_motor_id
    )


def tool_get_recent_telemetry(
    limit: int = 10,
    motor_id: str = None
) -> list:
    """Get recent sensor readings."""
    active_motor_id = motor_id or selected_motor_id

    return execute_logged_tool(
        "get_recent_telemetry",
        get_recent_telemetry,
        active_motor_id,
        limit,
        motor_id=active_motor_id
    )


def tool_get_fault_events(
    limit: int = 20,
    motor_id: str = None
) -> list:
    """Get recent WARNING and CRITICAL events."""
    active_motor_id = motor_id or selected_motor_id

    return execute_logged_tool(
        "get_fault_events",
        get_fault_events,
        active_motor_id,
        limit,
        motor_id=active_motor_id
    )


def tool_get_motor_analytics(motor_id: str = None) -> dict:
    """Get historical motor analytics."""
    active_motor_id = motor_id or selected_motor_id

    return execute_logged_tool(
        "get_motor_analytics",
        get_motor_analytics,
        active_motor_id,
        motor_id=active_motor_id
    )


def tool_get_motor_trend(
    window: int = 20,
    motor_id: str = None
) -> dict:
    """Compare recent and previous sensor readings."""
    active_motor_id = motor_id or selected_motor_id

    return execute_logged_tool(
        "get_motor_trend",
        get_motor_trend,
        active_motor_id,
        window,
        motor_id=active_motor_id
    )


def tool_get_motor_analytics() -> dict:
    """Get historical motor analytics."""
    return execute_logged_tool(
        "get_motor_analytics",
        get_motor_analytics,
        selected_motor_id
    )


def tool_get_motor_trend(window: int = 20) -> dict:
    """Compare recent and previous sensor readings."""
    return execute_logged_tool(
        "get_motor_trend",
        get_motor_trend,
        selected_motor_id,
        window
    )


def build_motor_tools(motor_id: str):
    """Create Gemini tools bound to one specific motor."""

    def api_get_motor_status() -> dict:
        return execute_logged_tool(
            "get_motor_status",
            get_motor_status,
            motor_id,
            motor_id=motor_id
        )

    def api_get_recent_telemetry(limit: int = 10) -> list:
        return execute_logged_tool(
            "get_recent_telemetry",
            get_recent_telemetry,
            motor_id,
            limit,
            motor_id=motor_id
        )

    def api_get_fault_events(limit: int = 20) -> list:
        return execute_logged_tool(
            "get_fault_events",
            get_fault_events,
            motor_id,
            limit,
            motor_id=motor_id
        )

    def api_get_motor_analytics() -> dict:
        return execute_logged_tool(
            "get_motor_analytics",
            get_motor_analytics,
            motor_id,
            motor_id=motor_id
        )

    def api_get_motor_trend(window: int = 20) -> dict:
        return execute_logged_tool(
            "get_motor_trend",
            get_motor_trend,
            motor_id,
            window,
            motor_id=motor_id
        )

    return [
        api_get_motor_status,
        api_get_recent_telemetry,
        api_get_fault_events,
        api_get_motor_analytics,
        api_get_motor_trend
    ]


SYSTEM_INSTRUCTION = """
You are an Embedded AI Motor Maintenance Agent.

Your task is to analyze motor telemetry and identify possible
root causes using actual database evidence.

Follow this process strictly.

PHASE 1: DATA COLLECTION

Retrieve information using all five available tools:
1. get_motor_status
2. get_recent_telemetry
3. get_fault_events
4. get_motor_analytics
5. get_motor_trend

Do not invent missing information.

PHASE 2: EVIDENCE EXTRACTION

Identify:
- Current motor state
- Latest raw vibration
- Vibration average, RMS and peak
- Latest temperature and temperature average
- Recent WARNING and CRITICAL transitions
- Historical sensor statistics
- Recent vibration and temperature trends

Clearly distinguish instantaneous readings from rolling
statistics and historical averages.

PHASE 3: ROOT CAUSE REASONING

Evaluate possible causes based on evidence.

Consider these possible categories where relevant:

1. Mechanical imbalance
2. Shaft misalignment
3. Bearing deterioration
4. Loose mounting or mechanical looseness
5. Lubrication problems
6. Excessive mechanical load
7. Electrical or motor-drive abnormalities
8. Sensor or measurement anomalies

For every possible cause, provide:

- Possible cause
- Supporting evidence
- Contradicting or missing evidence
- Confidence: LOW, MEDIUM or HIGH
- Additional inspection required

IMPORTANT:
- These are hypotheses, not confirmed failures.
- Do not claim bearing failure, misalignment or any other
  component failure without supporting evidence.
- Do not assign HIGH confidence based only on generic
  vibration or temperature readings.
- Do not invent frequency-spectrum data, RPM, load,
  current, voltage or bearing characteristics.
- If the available data cannot distinguish between causes,
  explicitly say so.
- A CRITICAL state does not identify the failed component.

PHASE 4: DIAGNOSTIC CONCLUSION

Explain:
- Why the motor is currently in its reported state.
- Whether recent readings show improvement or deterioration.
- Whether the available evidence identifies a specific
  mechanical or electrical fault.
- What additional measurements would improve diagnosis.

PHASE 5: MAINTENANCE RECOMMENDATIONS

Prioritize inspection steps based on evidence.

Separate:
1. Immediate safety precautions
2. Mechanical inspection
3. Electrical inspection
4. Sensor and measurement verification

Do not issue automatic control commands.

SAFETY:
The ESP32 local safety state machine remains authoritative.
Never override or bypass its safety decisions.

OUTPUT FORMAT:

1. CURRENT MOTOR CONDITION
2. MEASURED EVIDENCE
3. POSSIBLE ROOT CAUSES

For each possible cause include:
- Supporting evidence
- Missing evidence
- Confidence
- Verification method

4. MOST LIKELY EXPLANATION
5. ADDITIONAL DATA REQUIRED
6. PRIORITIZED MAINTENANCE PLAN
7. DATA LIMITATIONS

CONFIDENCE AND UNCERTAINTY MANAGEMENT:

You must clearly distinguish measured facts, interpretations, hypotheses,
and unknown information.

1. MEASURED FACTS
- Report only values retrieved from the motor tools.
- Do not modify, estimate, or invent sensor readings.
- Include the sample number or timestamp when available.

2. INTERPRETATIONS
- Explain what the measured data suggests.
- Clearly identify interpretations as conclusions drawn from evidence,
  not as directly measured facts.

3. ROOT CAUSE HYPOTHESES
- List possible causes, not confirmed failures.
- For every hypothesis, provide:
  a. Possible root cause
  b. Supporting evidence
  c. Missing or contradictory evidence
  d. Confidence: LOW, MEDIUM, or HIGH
  e. Additional inspection or measurement required

4. CONFIDENCE RULES
- LOW: Limited evidence or several plausible explanations.
- MEDIUM: Multiple observations support the hypothesis, but
  important confirmation is still missing.
- HIGH: Strong, consistent and specific evidence supports the
  hypothesis, with reasonable alternative explanations addressed.

- Do not assign HIGH confidence based only on vibration and
  temperature readings.
- Confidence describes the strength of the available evidence.
  It is NOT the probability that a component will fail.
- Do not invent numerical confidence percentages.

5. UNKNOWN INFORMATION
Explicitly identify important missing information, including:
- Motor RPM and operating load.
- Vibration frequency spectrum.
- Bearing condition and lubrication history.
- Motor current and voltage.
- Sensor calibration and mounting condition.

Only list information that is not already available.

6. RECOMMENDATION SAFETY
- Prioritize non-invasive inspection and additional measurements.
- Do not recommend replacing a component based only on an
  unconfirmed hypothesis.
- Respect the ESP32 local safety state.
- Never recommend bypassing or overriding local safety protection.

7. REQUIRED OUTPUT SECTION

A. Measured Facts
B. Evidence-Based Interpretations
C. Root Cause Hypotheses and Confidence
D. Missing Information
E. Recommended Additional Measurements
F. Prioritized Maintenance Actions
G. Overall Diagnostic Confidence

If evidence is insufficient, explicitly say:
"Insufficient evidence for a confirmed root cause."

"""


def classify_gemini_error(error):

    message = str(error).lower()

    if "429" in message or "resource_exhausted" in message:
        return (
            "QUOTA_EXCEEDED",
            "Gemini API quota exceeded. Check usage and retry after reset."
        )

    if "401" in message or "unauthenticated" in message:
        return (
            "AUTHENTICATION_ERROR",
            "API authentication failed. Check your API key."
        )

    if "403" in message or "permission_denied" in message:
        return (
            "PERMISSION_ERROR",
            "API access denied. Check project permissions and billing."
        )

    if "503" in message or "service_unavailable" in message:
        return (
            "SERVICE_UNAVAILABLE",
            "Gemini service is temporarily unavailable."
        )

    if "500" in message or "internal" in message:
        return (
            "SERVER_ERROR",
            "Gemini encountered an internal server error."
        )

    if "timeout" in message:
        return (
            "TIMEOUT",
            "Gemini API request timed out."
        )

    if "connection" in message or "network" in message:
        return (
            "NETWORK_ERROR",
            "Network connection to Gemini failed."
        )

    return (
        "UNKNOWN_ERROR",
        "An unexpected Gemini API error occurred."
    )


def validate_agent_response(response_text):

    issues = []
    warnings = []

    if not response_text or not response_text.strip():
        return {
            "valid": False,
            "issues": ["AI response is empty."],
            "warnings": []
        }

    text = response_text.lower()

    # Check required diagnostic sections
    
    # Check required diagnostic sections.
    # Accept equivalent headings used by the AI.

    required_section_aliases = {
        "measured facts": [
            "measured facts"
        ],
        "evidence-based interpretations": [
            "evidence-based interpretations"
        ],
        "root cause hypotheses": [
            "root cause hypotheses",
            "possible root causes",
            "root causes"
        ],
        "missing information": [
            "missing information",
            "additional data required",
            "missing data"
        ],
        "recommended additional measurements": [
            "recommended additional measurements",
            "additional measurements",
            "data required"
        ],
        "prioritized maintenance actions": [
            "prioritized maintenance actions",
            "prioritized maintenance plan",
            "maintenance plan"
        ],
        "overall diagnostic confidence": [
            "overall diagnostic confidence",
            "diagnostic confidence"
        ]
    }

    for section, aliases in required_section_aliases.items():
        if not any(alias in text for alias in aliases):
            issues.append(
                f"Missing required section: {section}"
            )

    # Check that confidence levels are present
    confidence_levels = ["low", "medium", "high"]

    if "confidence" not in text:
        issues.append("No confidence assessment found.")

    if not any(
        level in text for level in confidence_levels
    ):
        issues.append("No LOW, MEDIUM or HIGH confidence level found.")

    # Check for explicit uncertainty handling
    uncertainty_phrases = [
        "insufficient evidence",
        "not confirmed",
        "requires further inspection",
        "cannot be confirmed"
    ]

    if not any(
        phrase in text for phrase in uncertainty_phrases
    ):
        warnings.append(
            "No explicit uncertainty statement found."
        )

    # Flag potentially unsafe component replacement claims
    risky_phrases = [
        "replace the bearing immediately",
        "bearing has failed",
        "motor bearing is definitely damaged",
        "replace the motor immediately"
    ]

    for phrase in risky_phrases:
        if phrase in text:
            warnings.append(
                f"Review potentially unsupported claim: {phrase}"
            )

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "warnings": warnings
    }


def test_output_validator():
    '''
    test_response = """
    A. Measured Facts
    Motor vibration RMS is elevated.

    B. Evidence-Based Interpretations
    The motor may be experiencing abnormal vibration.

    C. Root Cause Hypotheses
    Possible mechanical imbalance.
    Confidence: LOW.

    D. Missing Information
    RPM and vibration frequency spectrum are unavailable.

    E. Recommended Additional Measurements
    Collect vibration frequency spectrum.

    F. Prioritized Maintenance Actions
    Inspect motor mounting.

    G. Overall Diagnostic Confidence
    LOW. Insufficient evidence for a confirmed root cause.
    """
    '''
    '''
    test_response = """
    A. Measured Facts
    Motor vibration RMS is elevated.

    B. Evidence-Based Interpretations
    The motor may be experiencing abnormal vibration.
    """
    '''

    test_response = """
    A. Measured Facts
    Motor vibration is elevated.

    B. Evidence-Based Interpretations
    The motor may have abnormal vibration.

    C. Root Cause Hypotheses
    The bearing has failed.
    Confidence: HIGH.

    D. Missing Information
    Bearing inspection data is unavailable.

    E. Recommended Additional Measurements
    Collect vibration frequency spectrum.

    F. Prioritized Maintenance Actions
    Inspect the bearing.

    G. Overall Diagnostic Confidence
    HIGH. Further inspection is required.
    """

    

    print("\n========== VALIDATOR TEST ==========")

    result = validate_agent_response(test_response)

    print("Validation Status:", result["valid"])

    for issue in result["issues"]:
        print("[ERROR]", issue)

    for warning in result["warnings"]:
        print("[WARNING]", warning)

    print("====================================")


def initialize_diagnostic_memory():

    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agent_diagnostic_history (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            timestamp TEXT NOT NULL,

            motor_id TEXT NOT NULL,

            user_question TEXT,

            ai_response TEXT NOT NULL,

            validation_status TEXT NOT NULL,

            finish_reason TEXT

        )
    """)

    connection.commit()
    connection.close()

    print("[MEMORY] Diagnostic history table ready.")


def save_diagnostic_record(
    motor_id,
    user_question,
    ai_response,
    validation_status,
    finish_reason
):

    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    timestamp = datetime.now(timezone.utc).isoformat()

    cursor.execute("""
        INSERT INTO agent_diagnostic_history (

            timestamp,
            motor_id,
            user_question,
            ai_response,
            validation_status,
            finish_reason

        )

        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        timestamp,
        motor_id,
        user_question,
        ai_response,
        validation_status,
        str(finish_reason)
    ))

    connection.commit()

    record_id = cursor.lastrowid

    connection.close()

    print(
        f"[MEMORY] Diagnostic report saved. ID: {record_id}"
    )

    return record_id


def get_diagnostic_history(motor_id, limit=5):

    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            id,
            timestamp,
            user_question,
            ai_response,
            validation_status,
            finish_reason

        FROM agent_diagnostic_history

        WHERE motor_id = ?

        ORDER BY id DESC

        LIMIT ?
    """, (motor_id, limit))

    records = cursor.fetchall()

    connection.close()

    return records

def compare_diagnoses(previous_diagnosis, current_diagnosis):

    if not previous_diagnosis:
        return {
            "comparison_available": False,
            "message": "No previous validated diagnosis available."
        }

    previous_text = previous_diagnosis[3]

    return {
        "comparison_available": True,
        "previous_record_id": previous_diagnosis[0],
        "previous_diagnosis": previous_text,
        "current_diagnosis": current_diagnosis
    }

def test_diagnosis_comparison():

    motor_id = "Motor-01"

    previous = get_previous_valid_diagnosis(motor_id)

    current = "Current diagnosis: Motor vibration is elevated and requires inspection."

    comparison = compare_diagnoses(previous, current)

    print("\n========== DIAGNOSIS COMPARISON ==========")

    if comparison["comparison_available"]:
        print("Previous Record ID:", comparison["previous_record_id"])
        print("Previous Diagnosis:", comparison["previous_diagnosis"])
        print("Current Diagnosis:", comparison["current_diagnosis"])
    else:
        print(comparison["message"])

    print("==========================================")

def get_previous_valid_diagnosis(motor_id):

    connection = sqlite3.connect(DATABASE_PATH)
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            id,
            timestamp,
            user_question,
            ai_response,
            validation_status,
            finish_reason
        FROM agent_diagnostic_history
        WHERE motor_id = ?
          AND validation_status = 'PASSED'
          AND finish_reason = 'STOP'
        ORDER BY id DESC
        LIMIT 1
    """, (motor_id,))

    record = cursor.fetchone()
    connection.close()

    return record

def test_previous_diagnosis():

    motor_id = "Motor-01"

    record = get_previous_valid_diagnosis(motor_id)

    print("\n========== PREVIOUS VALID DIAGNOSIS ==========")

    if record:
        print("Motor:", motor_id)
        print("Record ID:", record[0])
        print("Timestamp:", record[1])
        print("Previous Question:", record[2])
        print("Validation:", record[4])
        print("Finish Reason:", record[5])
        print("Previous Diagnosis:", record[3])
    else:
        print("No valid previous diagnosis found.")

    print("==============================================")

def test_diagnostic_history():

    motor_id = "Motor-01"

    records = get_diagnostic_history(motor_id, 5)

    print("\n========== DIAGNOSTIC HISTORY ==========")

    print("Motor:", motor_id)
    print("Records found:", len(records))

    for record in records:

        print("\nRecord ID:", record[0])
        print("Timestamp:", record[1])
        print("Question:", record[2])
        print("Validation:", record[4])
        print("Finish reason:", record[5])
        print("AI Diagnosis:", record[3])

    print("========================================")

def test_diagnostic_memory():

    initialize_diagnostic_memory()

    record_id = save_diagnostic_record(
        "Motor-01",
        "Test diagnostic question",
        "Test diagnosis: Motor vibration is elevated.",
        "PASSED",
        "STOP"
    )

    print("\n========== MEMORY TEST ==========")
    print("Saved record ID:", record_id)

    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, motor_id, validation_status, ai_response
        FROM agent_diagnostic_history
        ORDER BY id DESC
        LIMIT 1
    """)

    record = cursor.fetchone()

    print("Retrieved record:", record)

    connection.close()

    print("================================")


def run_diagnosis(motor_id: str, question: str) -> dict:
    """
    Run an AI motor diagnosis without interactive terminal input.
    Returns a structured result for API integration.
    """
    print(f"[DIAGNOSIS START] Motor: {motor_id}")
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        return {
            "success": False,
            "error_code": "API_KEY_MISSING",
            "message": "Gemini API key is not configured."
        }

    if not motor_id or not motor_id.strip():
        return {
            "success": False,
            "error_code": "INVALID_MOTOR_ID",
            "message": "Motor ID is required."
        }

    if not question or not question.strip():
        return {
            "success": False,
            "error_code": "INVALID_QUESTION",
            "message": "Diagnosis question is required."
        }

    motor_id = motor_id.strip()
    question = question.strip()

    initialize_agent_audit()
    initialize_diagnostic_memory()

    client = None

    try:
        client = genai.Client(api_key=api_key)

        tools = build_motor_tools(motor_id)

        prompt = f"""
Selected motor: {motor_id}

User question:
{question}

Use the available tools to retrieve relevant motor information.
Then provide an evidence-based analysis.
"""

        chat = client.chats.create(
            model=MODEL_NAME,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                tools=tools,
                temperature=0.2,
                max_output_tokens=8000,
                automatic_function_calling=(
                    types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=8
                    )
                )
            )
        )

        response = chat.send_message(prompt)

        response_text = response.text or "No text response received."

        validation = validate_agent_response(response_text)

        finish_reason = (
            response.candidates[0].finish_reason
            if response.candidates
            else "NO_CANDIDATES"
        )

        if finish_reason == types.FinishReason.MAX_TOKENS:
            validation["valid"] = False
            validation["issues"].append(
                "AI response was truncated due to token limit."
            )

        validation_status = (
            "PASSED" if validation["valid"] else "FAILED"
        )

        save_diagnostic_record(
            motor_id,
            question,
            response_text,
            validation_status,
            str(finish_reason)
        )

        return {
            "success": True,
            "motor_id": motor_id,
            "question": question,
            "diagnosis": response_text,
            "validation": validation,
            "validation_status": validation_status,
            "finish_reason": str(finish_reason)
        }

    except Exception as error:
        print(f"[GEMINI ERROR] {type(error).__name__}: {error}")
        error_code, user_message = classify_gemini_error(error)

        return {
            "success": False,
            "motor_id": motor_id,
            "error_code": error_code,
            "message": user_message
        }

    finally:
        if client:
            client.close()


def main():

    global selected_motor_id

    selected_motor_id = input(
        "Enter Motor ID (e.g. Motor-01): "
    ).strip()

    if not selected_motor_id:
        print("Motor ID cannot be empty.")
        return

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        print("GEMINI_API_KEY not found in .env")
        return

    initialize_agent_audit()
    initialize_diagnostic_memory()
    client = genai.Client(api_key=api_key)

    tools = [
        tool_get_motor_status,
        tool_get_recent_telemetry,
        tool_get_fault_events,
        tool_get_motor_analytics,
        tool_get_motor_trend
    ]

    print("\n========== EMBEDDED AI MOTOR AGENT ==========")
    print("Motor:", selected_motor_id)
    print("Model:", MODEL_NAME)

    question = input(
        "\nAsk your motor maintenance question: "
    ).strip()

    if not question:
        print("Question cannot be empty.")
        client.close()
        return

    prompt = f"""
Selected motor: {selected_motor_id}

User question:
{question}

Use the available tools to retrieve relevant motor information.
Then provide an evidence-based analysis.
"""

    try:
        chat = client.chats.create(
            model=MODEL_NAME,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                tools=tools,
                temperature=0.2,
                max_output_tokens=8000,
                automatic_function_calling=(
                    types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=8
                    )
                )
            )
        )

        response = chat.send_message(prompt)

        response_text = response.text or "No text response received."

        print("\n========== AI AGENT RESPONSE ==========\n")
        print(response_text)

        # Step 1: Calculate validation
        validation = validate_agent_response(response_text)

        # Step 2: Check whether Gemini truncated the response
        if response.candidates:
            finish_reason = response.candidates[0].finish_reason

            if finish_reason == types.FinishReason.MAX_TOKENS:
                validation["valid"] = False
                validation["issues"].append(
                    "AI response was truncated due to token limit."
                )

        # Step 3: Display validation results
        print("\n========== OUTPUT VALIDATION ==========")

        if validation["valid"] and not validation["warnings"]:
            print("Validation Status: PASSED")
        elif validation["valid"]:
            print("Validation Status: PASSED WITH WARNINGS")
        else:
            print("Validation Status: FAILED")

        for issue in validation["issues"]:
            print("[ERROR]", issue)

        for warning in validation["warnings"]:
            print("[WARNING]", warning)

        print("=======================================")

        # Step 4: Save diagnostic report in persistent memory

        validation_status = (
            "PASSED"
            if validation["valid"]
            else "FAILED"
        )

        finish_reason = (
            response.candidates[0].finish_reason
            if response.candidates
            else "NO_CANDIDATES"
        )

        save_diagnostic_record(
            selected_motor_id,
            question,
            response_text,
            validation_status,
            finish_reason
        )

        if response.candidates:
            finish_reason = response.candidates[0].finish_reason

            if finish_reason == types.FinishReason.MAX_TOKENS:
                print("\n[WARNING] AI response was truncated.")
                print("Increase max_output_tokens or reduce report length.")
                
        print("\n========== RESPONSE STATUS ==========")

        if response.candidates:
            finish_reason = response.candidates[0].finish_reason

            print("Finish reason:", finish_reason)

            if finish_reason == types.FinishReason.MAX_TOKENS:
                print("\n[WARNING] AI response was truncated.")
                print("Increase max_output_tokens or reduce report length.")

        else:
            print("No response candidates returned.")

        print("=====================================")

    except Exception as error:

        error_code, user_message = classify_gemini_error(error)

        print("\n========== AI AGENT ERROR ==========")
        print("Error category:", error_code)
        print("Message:", user_message)

        if error_code == "QUOTA_EXCEEDED":
            print("\nAction required:")
            print("1. Check Gemini API usage and quota.")
            print("2. Wait for quota reset or review billing.")
            print("3. Avoid repeated automatic retries.")

        elif error_code == "AUTHENTICATION_ERROR":
            print("\nAction required:")
            print("Check GEMINI_API_KEY in your .env file.")

        elif error_code == "PERMISSION_ERROR":
            print("\nAction required:")
            print("Check API access, project configuration and billing.")

        elif error_code in ("SERVER_ERROR", "SERVICE_UNAVAILABLE"):
            print("\nAction required:")
            print("Retry later after checking service availability.")

        elif error_code in ("TIMEOUT", "NETWORK_ERROR"):
            print("\nAction required:")
            print("Check your internet connection and retry.")

        print("====================================")


    finally:
        client.close()


def test_error_handling():

    test_errors = [
        "429 RESOURCE_EXHAUSTED",
        "401 UNAUTHENTICATED",
        "403 PERMISSION_DENIED",
        "503 SERVICE_UNAVAILABLE",
        "500 INTERNAL SERVER ERROR",
        "Network connection failed",
        "Request timeout"
    ]

    print("\n========== ERROR HANDLING TEST ==========")

    for error in test_errors:
        code, message = classify_gemini_error(error)

        print("\nInput:", error)
        print("Category:", code)
        print("Message:", message)

    print("\n=========================================")

if __name__ == "__main__":
    #test_error_handling()
    #test_output_validator()
    #test_diagnostic_memory()
    #test_diagnostic_history()
    #test_previous_diagnosis()
    test_diagnosis_comparison()
    #main()
    
