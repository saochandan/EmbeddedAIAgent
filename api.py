
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from motor_agent import run_diagnosis, get_diagnostic_history
from datetime import datetime, timezone

from motor_tools import (
    get_motor_status,
    get_recent_telemetry,
    get_fault_events,
    get_motor_analytics
)

class DiagnosisRequest(BaseModel):
    question: str = Field(
        min_length=10,
        max_length=2000,
        description="Question about motor condition or maintenance"
    )

app = FastAPI(
    title="Embedded AI Motor Agent",
    description="REST API for intelligent motor monitoring and diagnostics",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "application": "Embedded AI Motor Agent",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/motors/{motor_id}/status")
def motor_status(motor_id: str):

    result = get_motor_status(motor_id)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result


@app.get("/motors/{motor_id}/telemetry")
def motor_telemetry(motor_id: str, limit: int = 10):

    result = get_recent_telemetry(motor_id, limit)

    return {
        "motor_id": motor_id,
        "records_returned": len(result),
        "telemetry": result
    }


@app.get("/motors/{motor_id}/faults")
def motor_faults(motor_id: str, limit: int = 20):

    result = get_fault_events(motor_id, limit)

    return {
        "motor_id": motor_id,
        "fault_events_returned": len(result),
        "fault_events": result
    }


@app.get("/motors/{motor_id}/analytics")
def motor_analytics(motor_id: str):

    result = get_motor_analytics(motor_id)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"]
        )

    return result


@app.post("/motors/{motor_id}/diagnose")
def diagnose_motor(
    motor_id: str,
    request: DiagnosisRequest
):
    # Verify that the motor exists
    status = get_motor_status(motor_id)

    if "error" in status:
        raise HTTPException(
            status_code=404,
            detail=status["error"]
        )

    # Run AI diagnosis
    result = run_diagnosis(
        motor_id,
        request.question
    )

    # Handle AI errors
    if not result.get("success"):
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": result.get("error_code"),
                "message": result.get("message")
            }
        )

    return result


@app.get("/motors/{motor_id}/diagnosis-history")
def get_motor_diagnosis_history(
    motor_id: str,
    limit: int = 5
):
    # Verify motor exists
    status = get_motor_status(motor_id)

    if "error" in status:
        raise HTTPException(
            status_code=404,
            detail=status["error"]
        )

    # Validate limit
    if limit < 1 or limit > 50:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 50."
        )

    # Retrieve saved diagnostic records
    records = get_diagnostic_history(motor_id, limit)

    history = []

    for record in records:
        history.append({
            "id": record[0],
            "timestamp": record[1],
            "question": record[2],
            "diagnosis": record[3],
            "validation_status": record[4],
            "finish_reason": record[5]
        })

    return {
        "motor_id": motor_id,
        "records_returned": len(history),
        "history": history
    }
