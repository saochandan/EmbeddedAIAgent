
#include <Arduino.h>
#include <math.h>
#include <WiFi.h>
#include <PubSubClient.h>

// ==========================================
// 1. CONFIGURATION
// ==========================================

// Sampling
const unsigned long SAMPLE_INTERVAL = 1000;
const int WINDOW_SIZE = 5;

// Wi-Fi
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASSWORD = "";

// MQTT
const char* MQTT_HOST = "host.wokwi.internal";
const int MQTT_PORT = 1883;

const char* MQTT_TOPIC =
    "embedded-agent/motor-01/telemetry";

const char* MQTT_CLIENT_ID = "ESP32-Motor-01";

// Warning thresholds
const float VIBRATION_WARNING = 2.0;
const float TEMPERATURE_WARNING = 42.0;

// Critical thresholds
const float VIBRATION_CRITICAL = 3.5;
const float TEMPERATURE_CRITICAL = 50.0;

// Recovery thresholds
const float VIBRATION_RECOVERY = 1.8;
const float TEMPERATURE_RECOVERY = 40.0;

// Persistence requirements
const int WARNING_SAMPLES_REQUIRED = 2;
const int CRITICAL_SAMPLES_REQUIRED = 5;
const int RECOVERY_SAMPLES_REQUIRED = 5;


// ==========================================
// 2. GLOBAL VARIABLES
// ==========================================

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

unsigned long previousMillis = 0;
unsigned long lastMqttAttempt = 0;

const unsigned long MQTT_RETRY_INTERVAL = 3000;

int sampleNumber = 0;

// Sensor buffers
float vibrationBuffer[WINDOW_SIZE] = {0};
float temperatureBuffer[WINDOW_SIZE] = {0};

int bufferIndex = 0;
int samplesInBuffer = 0;

// Raw sensor readings
float vibration = 0;
float temperature = 0;

// Signal processing results
float vibrationAverage = 0;
float vibrationRMS = 0;
float vibrationPeak = 0;
float temperatureAverage = 0;


// ==========================================
// 3. MOTOR STATE MACHINE
// ==========================================

enum MotorState {
    NORMAL,
    WARNING,
    CRITICAL,
    RECOVERY
};

MotorState motorState = NORMAL;

int warningCounter = 0;
int healthyCounter = 0;
int recoveryCounter = 0;


const char* getStateName(MotorState state) {

    switch (state) {

        case NORMAL:
            return "NORMAL";

        case WARNING:
            return "WARNING";

        case CRITICAL:
            return "CRITICAL";

        case RECOVERY:
            return "RECOVERY";

        default:
            return "UNKNOWN";
    }
}


// ==========================================
// 4. WIFI CONNECTION
// ==========================================

void connectWiFi() {

    Serial.println();
    Serial.print("Connecting to Wi-Fi");

    WiFi.begin(WIFI_SSID, WIFI_PASSWORD, 6);

    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }

    Serial.println("\nWi-Fi Connected!");

    Serial.print("IP Address: ");
    Serial.println(WiFi.localIP());
}


// ==========================================
// 5. MQTT CONNECTION
// ==========================================

void connectMQTT() {

    mqtt.setServer(MQTT_HOST, MQTT_PORT);
    mqtt.setKeepAlive(30);
    mqtt.setSocketTimeout(5);

    Serial.println("Connecting to MQTT Broker...");

    while (!mqtt.connected()) {

        if (mqtt.connect(MQTT_CLIENT_ID)) {

            Serial.println("MQTT Connected!");

        } else {

            Serial.print("MQTT connection failed. State: ");
            Serial.println(mqtt.state());

            delay(2000);
        }
    }
}


void maintainConnections() {

    if (WiFi.status() != WL_CONNECTED) {
        connectWiFi();
    }

    if (!mqtt.connected()) {

        unsigned long now = millis();

        if (now - lastMqttAttempt >= MQTT_RETRY_INTERVAL) {

            lastMqttAttempt = now;

            if (mqtt.connect(MQTT_CLIENT_ID)) {
                Serial.println("MQTT Reconnected!");
            } else {
                Serial.print("MQTT reconnect failed: ");
                Serial.println(mqtt.state());
            }
        }
    }

    if (mqtt.connected()) {
        mqtt.loop();
    }
}


// ==========================================
// 6. SENSOR SIMULATION
// ==========================================

void generateSensorData() {

    float baseVibration =
        1.2 + 0.15 * sin(sampleNumber * 0.3);

    float baseTemperature =
        38.0 + 0.5 * sin(sampleNumber * 0.1);

    // Inject abnormal motor condition
    if (sampleNumber % 15 >= 10) {

        baseVibration += 2.5;
        baseTemperature += 8.0;
    }

    vibration = baseVibration;
    temperature = baseTemperature;
}


// ==========================================
// 7. SIGNAL PROCESSING
// ==========================================

void updateBuffers() {

    vibrationBuffer[bufferIndex] = vibration;
    temperatureBuffer[bufferIndex] = temperature;

    bufferIndex = (bufferIndex + 1) % WINDOW_SIZE;

    if (samplesInBuffer < WINDOW_SIZE) {
        samplesInBuffer++;
    }
}


void calculateStatistics() {

    float vibrationSum = 0;
    float vibrationSquareSum = 0;
    float temperatureSum = 0;

    vibrationPeak = 0;

    for (int i = 0; i < samplesInBuffer; i++) {

        float v = vibrationBuffer[i];
        float t = temperatureBuffer[i];

        vibrationSum += v;
        vibrationSquareSum += v * v;
        temperatureSum += t;

        if (v > vibrationPeak) {
            vibrationPeak = v;
        }
    }

    vibrationAverage =
        vibrationSum / samplesInBuffer;

    vibrationRMS =
        sqrt(vibrationSquareSum / samplesInBuffer);

    temperatureAverage =
        temperatureSum / samplesInBuffer;
}


// ==========================================
// 8. LOCAL ANOMALY DETECTION
// ==========================================

void updateMotorState() {

    bool criticalCondition =
        vibrationRMS >= VIBRATION_CRITICAL ||
        temperatureAverage >= TEMPERATURE_CRITICAL;

    bool warningCondition =
        vibrationRMS >= VIBRATION_WARNING ||
        temperatureAverage >= TEMPERATURE_WARNING;

    bool healthyCondition =
        vibrationRMS < VIBRATION_RECOVERY &&
        temperatureAverage < TEMPERATURE_RECOVERY;

    MotorState previousState = motorState;

    switch (motorState) {

        case NORMAL:

            if (criticalCondition) {

                motorState = CRITICAL;
                warningCounter = 0;
                healthyCounter = 0;

            } else if (warningCondition) {

                warningCounter++;

                if (warningCounter >= WARNING_SAMPLES_REQUIRED) {
                    motorState = WARNING;
                    warningCounter = 0;
                    healthyCounter = 0;
                }

            } else {

                warningCounter = 0;
            }

            break;


        case WARNING:

            if (criticalCondition) {

                motorState = CRITICAL;
                healthyCounter = 0;

            } else if (warningCondition) {

                warningCounter++;

                if (warningCounter >= CRITICAL_SAMPLES_REQUIRED) {
                    motorState = CRITICAL;
                    healthyCounter = 0;
                }

            } else if (healthyCondition) {

                warningCounter = 0;
                healthyCounter++;

                if (healthyCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = RECOVERY;
                    recoveryCounter = 0;
                }

            } else {

                warningCounter = 0;
                healthyCounter = 0;
            }

            break;


        case CRITICAL:

            warningCounter = 0;

            // Critical state remains latched.
            // It cannot downgrade directly to WARNING.

            if (healthyCondition) {

                healthyCounter++;

                if (healthyCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = RECOVERY;
                    recoveryCounter = 0;
                }

            } else {

                healthyCounter = 0;
            }

            break;


        case RECOVERY:

            if (criticalCondition) {

                motorState = CRITICAL;
                healthyCounter = 0;
                recoveryCounter = 0;

            } else if (warningCondition) {

                motorState = WARNING;
                warningCounter = 1;
                healthyCounter = 0;
                recoveryCounter = 0;

            } else if (healthyCondition) {

                recoveryCounter++;

                if (recoveryCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = NORMAL;
                    warningCounter = 0;
                    healthyCounter = 0;
                    recoveryCounter = 0;
                }

            } else {

                recoveryCounter = 0;
                healthyCounter = 0;
            }

            break;
    }

    if (previousState != motorState) {

        Serial.println();
        Serial.println("========== STATE CHANGE ==========");

        Serial.printf(
            "%s -> %s\n",
            getStateName(previousState),
            getStateName(motorState)
        );

        Serial.println("==================================");
    }
}


// ==========================================
// 9. MQTT TELEMETRY PUBLISHING
// ==========================================

void publishTelemetry() {

    if (!mqtt.connected()) {
        Serial.println("MQTT unavailable. Telemetry not published.");
        return;
    }

    char payload[320];

    int length = snprintf(
        payload,
        sizeof(payload),

        "{"
        "\"motor_id\":\"Motor-01\","
        "\"sample\":%d,"
        "\"uptime_ms\":%lu,"
        "\"vibration\":%.2f,"
        "\"temperature\":%.2f,"
        "\"vibration_average\":%.2f,"
        "\"vibration_rms\":%.2f,"
        "\"vibration_peak\":%.2f,"
        "\"temperature_average\":%.2f,"
        "\"state\":\"%s\""
        "}",

        sampleNumber,
        millis(),
        vibration,
        temperature,
        vibrationAverage,
        vibrationRMS,
        vibrationPeak,
        temperatureAverage,
        getStateName(motorState)
    );

    if (length < 0 || length >= sizeof(payload)) {
        Serial.println("Telemetry JSON formatting failed.");
        return;
    }

    if (mqtt.publish(MQTT_TOPIC, payload)) {

        Serial.print("MQTT Published: ");
        Serial.println(payload);

    } else {

        Serial.println("MQTT publish failed.");
    }
}


// ==========================================
// 10. SETUP
// ==========================================

void setup() {

    Serial.begin(115200);
    delay(1000);

    Serial.println();
    Serial.println("==================================");
    Serial.println(" Embedded AI Agent");
    Serial.println(" Integrated Motor Monitoring");
    Serial.println(" M2 + M3 + M4 + MQTT");
    Serial.println("==================================");

    connectWiFi();
    connectMQTT();
}


// ==========================================
// 11. MAIN LOOP
// ==========================================

void loop() {

    maintainConnections();

    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= SAMPLE_INTERVAL) {

        previousMillis = currentMillis;

        sampleNumber++;

        // Sensor simulation
        generateSensorData();

        // Signal processing
        updateBuffers();
        calculateStatistics();

        // Local anomaly detection
        updateMotorState();

        // Serial diagnostics
        Serial.println("----------------------------------");

        Serial.printf(
            "Motor-01 | Sample: %d\n",
            sampleNumber
        );

        Serial.printf(
            "Raw Vibration: %.2f mm/s\n",
            vibration
        );

        Serial.printf(
            "Raw Temperature: %.2f C\n",
            temperature
        );

        Serial.printf(
            "Vibration Average: %.2f mm/s\n",
            vibrationAverage
        );

        Serial.printf(
            "Vibration RMS: %.2f mm/s\n",
            vibrationRMS
        );

        Serial.printf(
            "Peak Vibration: %.2f mm/s\n",
            vibrationPeak
        );

        Serial.printf(
            "Average Temperature: %.2f C\n",
            temperatureAverage
        );

        Serial.printf(
            "Motor Health: %s\n",
            getStateName(motorState)
        );

        // Publish the actual locally calculated state
        publishTelemetry();
    }
}
