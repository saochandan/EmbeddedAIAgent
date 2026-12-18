
import streamlit as st
import requests
import plotly.express as px
from datetime import datetime, timezone
from io import BytesIO
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)

# -------------------------------
# PAGE CONFIGURATION
# -------------------------------

st.set_page_config(
    page_title="Embedded AI Motor Agent",
    page_icon="⚙️",
    layout="wide"
)

API_URL = "http://127.0.0.1:8000"

# -------------------------------
# DASHBOARD HEADER
# -------------------------------

st.title("⚙️ Embedded AI Motor Agent")
st.caption("Intelligent Motor Monitoring & Predictive Maintenance")

st.divider()

# -------------------------------
# MOTOR SELECTION
# -------------------------------

motor_id = st.sidebar.text_input(
    "Motor ID",
    value="Motor-01"
)

if st.sidebar.button("Refresh Data"):
    st.rerun()


# -------------------------------
# FETCH MOTOR STATUS
# -------------------------------

@st.fragment(run_every="5s")
def monitoring_panel():
    try:
        response = requests.get(
            f"{API_URL}/motors/{motor_id}/status",
            timeout=10
        )

        response.raise_for_status()
        motor_data = response.json()

        st.subheader("Motor Operational Status")

        # Extract motor information
        # Fetch latest telemetry
        telemetry_response = requests.get(
            f"{API_URL}/motors/{motor_id}/telemetry",
            timeout=10
        )

        telemetry_response.raise_for_status()

        telemetry_data = telemetry_response.json()
        records = telemetry_data.get("telemetry", [])

        if records:
            latest = records[0]
            telemetry_timestamp = latest.get("timestamp", "Unknown")

            vibration = latest.get("vibration", 0)
            temperature = latest.get("temperature", 0)
            vibration_rms = latest.get("vibration_rms", 0)
            vibration_peak = latest.get("vibration_peak", 0)
            sample_number = latest.get("sample", 0)
        else:
            vibration = temperature = 0
            vibration_rms = vibration_peak = 0
            sample_number = 0
            telemetry_timestamp = "No telemetry available"

        motor_state = motor_data.get("current_state", "UNKNOWN")

        # -------------------------------
        # MOTOR HEALTH STATUS
        # -------------------------------

        st.subheader("Motor Health")

        if motor_state == "NORMAL":
            st.success("🟢 NORMAL — Motor operating normally")

        elif motor_state == "WARNING":
            st.warning("🟡 WARNING — Attention required")

        elif motor_state == "CRITICAL":
            st.error("🔴 CRITICAL — Immediate inspection required")

        else:
            st.info(f"⚪ UNKNOWN — State: {motor_state}")

        # Display metrics
        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Motor ID", motor_id)
        col2.metric("Vibration", f"{vibration} mm/s")
        col3.metric("Temperature", f"{temperature} °C")
        col4.metric("Sample", sample_number)

        st.caption(f"Last Telemetry Received: {telemetry_timestamp}")
        
        # -------------------------------
        # TELEMETRY FRESHNESS CHECK
        # -------------------------------

        if records:
            try:
                received_time = datetime.fromisoformat(
                    telemetry_timestamp.replace("Z", "+00:00")
                )

                if received_time.tzinfo is None:
                    received_time = received_time.replace(
                        tzinfo=timezone.utc
                    )

                age_seconds = (
                    datetime.now(timezone.utc) - received_time
                ).total_seconds()

                if age_seconds > 30:
                    st.warning(
                        f"STALE TELEMETRY: Last update was "
                        f"{age_seconds:.0f} seconds ago."
                    )
                else:
                    st.success("Telemetry is up to date.")

            except (ValueError, TypeError, AttributeError):
                st.warning("Unable to determine telemetry freshness.")
        else:
            st.error("NO TELEMETRY: No motor readings available.")

        # -------------------------------
        # TELEMETRY TREND CHARTS
        # -------------------------------

        if records:

            import pandas as pd

            df = pd.DataFrame(records)

            # Convert timestamps
            df["timestamp"] = pd.to_datetime(df["timestamp"])

            # Sort oldest to newest
            df = df.sort_values("timestamp")

            st.divider()
            st.subheader("Motor Telemetry Trends")

            # Vibration chart
            fig_vibration = px.line(
                df,
                x="timestamp",
                y=["vibration", "vibration_average"],
                markers=True,
                title="Vibration Trend",
                labels={
                    "value": "Vibration (mm/s)",
                    "timestamp": "Time",
                    "variable": "Measurement"
                }
            )

            st.plotly_chart(fig_vibration, use_container_width=True)

            # Temperature chart
            fig_temperature = px.line(
                df,
                x="timestamp",
                y=["temperature", "temperature_average"],
                markers=True,
                title="Temperature Trend",
                labels={
                    "value": "Temperature (°C)",
                    "timestamp": "Time",
                    "variable": "Measurement"
                }
            )

            st.plotly_chart(fig_temperature, use_container_width=True)

            # -------------------------------
            # FAULT EVENT HISTORY
            # -------------------------------

            st.divider()
            st.subheader("Motor Fault History")

            fault_response = requests.get(
                f"{API_URL}/motors/{motor_id}/faults",
                timeout=10
            )

            fault_response.raise_for_status()

            fault_data = fault_response.json()
            fault_events = fault_data.get("fault_events", [])

            if fault_events:

                fault_df = pd.DataFrame(fault_events)

                fault_df["timestamp"] = pd.to_datetime(
                    fault_df["timestamp"]
                )

                fault_df = fault_df.sort_values(
                    "timestamp",
                    ascending=False
                )

                fault_df = fault_df.rename(columns={
                    "timestamp": "Event Time",
                    "previous_state": "Previous State",
                    "current_state": "New State",
                    "sample": "Sample",
                    "vibration": "Vibration (mm/s)",
                    "temperature": "Temperature (°C)"
                })

                st.metric(
                    "Total Fault Transitions",
                    fault_data.get("fault_events_returned", 0)
                )

                st.dataframe(
                    fault_df,
                    use_container_width=True,
                    hide_index=True
                )
                # -------------------------------
                # MOTOR STATE TRANSITION TIMELINE
                # -------------------------------

                st.subheader("Motor State Transition Timeline")

                timeline_df = pd.DataFrame(fault_events)

                timeline_df["timestamp"] = pd.to_datetime(
                    timeline_df["timestamp"]
                )

                timeline_df = timeline_df.sort_values("timestamp")

                timeline_df["transition"] = (
                    timeline_df["previous_state"]
                    + " → "
                    + timeline_df["current_state"]
                )

                fig_timeline = px.scatter(
                    timeline_df,
                    x="timestamp",
                    y="transition",
                    color="current_state",
                    hover_data=[
                        "sample",
                        "vibration",
                        "temperature"
                    ],
                    title="Motor State Transitions",
                    labels={
                        "timestamp": "Time",
                        "transition": "State Transition",
                        "current_state": "New State"
                    }
                )

                fig_timeline.update_traces(marker_size=14)

                st.plotly_chart(
                    fig_timeline,
                    use_container_width=True
                )

            else:
                st.info("No fault events recorded.")


            # -------------------------------
            # SAVED AI DIAGNOSIS HISTORY
            # -------------------------------

            st.divider()
            st.subheader("📚 Saved Diagnosis History")

            st.write(
                "Load previously saved AI diagnostic reports. "
                "This operation does not generate a new AI diagnosis."
            )

            if st.button("Load Saved Diagnoses"):

                try:
                    history_response = requests.get(
                        f"{API_URL}/motors/{motor_id}/diagnosis-history",
                        params={"limit": 10},
                        timeout=15
                    )

                    history_response.raise_for_status()

                    history_data = history_response.json()

                    st.session_state["diagnosis_history"] = history_data
                    st.session_state["history_motor_id"] = motor_id

                except requests.exceptions.RequestException as error:
                    st.error(f"Unable to load diagnosis history: {error}")

            # Display history only for the currently selected motor
            if (
                st.session_state.get("history_motor_id") == motor_id
                and "diagnosis_history" in st.session_state
            ):

                history_data = st.session_state["diagnosis_history"]
                history_records = history_data.get("history", [])

                if history_records:

                    # -------------------------------
                    # DIAGNOSTIC HISTORY SUMMARY
                    # -------------------------------

                    total_reports = len(history_records)

                    passed_count = sum(
                        1 for record in history_records
                        if record.get("validation_status") == "PASSED"
                    )

                    failed_count = sum(
                        1 for record in history_records
                        if record.get("validation_status") == "FAILED"
                    )

                    latest_diagnosis_time = history_records[0].get(
                        "timestamp", "Unknown"
                    )

                    st.subheader("Diagnostic Summary")

                    col1, col2, col3, col4 = st.columns(4)

                    col1.metric("Total Reports", total_reports)
                    col2.metric("Validation Passed", passed_count)
                    col3.metric("Validation Failed", failed_count)
                    col4.metric(
                        "Latest Diagnosis",
                        latest_diagnosis_time[:10]
                    )

                    st.success(
                        f"Loaded {total_reports} saved diagnosis reports."
                    )

                    record_labels = {
                        record["id"]: (
                            f"Record #{record['id']} | "
                            f"{record.get('timestamp', 'Unknown time')} | "
                            f"{record.get('validation_status', 'UNKNOWN')}"
                        )
                        for record in history_records
                    }

                    selected_id = st.selectbox(
                        "Select a saved diagnosis",
                        options=list(record_labels.keys()),
                        format_func=lambda record_id: record_labels[record_id]
                    )

                    selected_record = next(
                        record for record in history_records
                        if record["id"] == selected_id
                    )

                    st.subheader(
                        f"Diagnostic Report — Record #{selected_id}"
                    )

                    st.write(
                        "Validation Status:",
                        selected_record.get("validation_status", "UNKNOWN")
                    )

                    st.write(
                        "Timestamp:",
                        selected_record.get("timestamp", "Unknown")
                    )

                    st.markdown(
                        selected_record.get(
                            "diagnosis",
                            "No diagnosis available."
                        )
                    )
                    # -------------------------------
                    # PDF DIAGNOSTIC REPORT EXPORT
                    # -------------------------------

                    pdf_buffer = BytesIO()

                    pdf = SimpleDocTemplate(
                        pdf_buffer,
                        pagesize=A4,
                        rightMargin=20 * mm,
                        leftMargin=20 * mm,
                        topMargin=20 * mm,
                        bottomMargin=20 * mm
                    )

                    styles = getSampleStyleSheet()

                    story = []

                    story.append(
                        Paragraph(
                            "Embedded AI Motor Agent",
                            styles["Title"]
                        )
                    )

                    story.append(
                        Paragraph(
                            "Motor Diagnostic Report",
                            styles["Heading2"]
                        )
                    )

                    story.append(Spacer(1, 12))

                    story.append(
                        Paragraph(
                            f"<b>Motor ID:</b> {escape(motor_id)}",
                            styles["Normal"]
                        )
                    )

                    story.append(
                        Paragraph(
                            f"<b>Report ID:</b> {selected_id}",
                            styles["Normal"]
                        )
                    )

                    story.append(
                        Paragraph(
                            f"<b>Timestamp:</b> "
                            f"{escape(str(selected_record.get('timestamp', 'Unknown')))}",
                            styles["Normal"]
                        )
                    )

                    story.append(
                        Paragraph(
                            f"<b>Validation:</b> "
                            f"{escape(str(selected_record.get('validation_status', 'UNKNOWN')))}",
                            styles["Normal"]
                        )
                    )

                    story.append(Spacer(1, 20))

                    story.append(
                        Paragraph(
                            "AI Diagnostic Findings",
                            styles["Heading2"]
                        )
                    )

                    diagnosis_text = selected_record.get(
                        "diagnosis",
                        "No diagnosis available."
                    )

                    diagnosis_html = escape(diagnosis_text).replace(
                        "\n",
                        "<br/>"
                    )

                    story.append(
                        Paragraph(
                            diagnosis_html,
                            styles["BodyText"]
                        )
                    )

                    pdf.build(story)

                    pdf_buffer.seek(0)

                    st.download_button(
                        label="Download Diagnostic Report (PDF)",
                        data=pdf_buffer.getvalue(),
                        file_name=f"{motor_id}_diagnosis_{selected_id}.pdf",
                        mime="application/pdf"
                    )
                    with st.expander("View Diagnosis Metadata"):
                        st.json(selected_record)

                else:
                    st.info("No saved diagnosis reports found.")

            else:
                st.info("Click 'Load Saved Diagnoses' to view previous reports.")

        with st.expander("View Raw API Response"):
            st.json(motor_data)

    except requests.exceptions.HTTPError as error:
        if error.response is not None:
            if error.response.status_code == 404:
                st.error(
                    f"Motor '{motor_id}' not found. "
                    "Please check the Motor ID."
                )
            else:
                st.error(
                    f"FastAPI returned HTTP "
                    f"{error.response.status_code}: {error}"
                )
        else:
            st.error(f"API request failed: {error}")

    except requests.exceptions.ConnectionError:
        st.error(
            "Cannot connect to FastAPI. "
            "Please check whether the API server is running."
        )

    except requests.exceptions.RequestException as error:
        st.error(f"API request failed: {error}")

    except ValueError as error:
        st.error(f"Invalid API response: {error}")

monitoring_panel()