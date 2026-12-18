
/*
#include <Arduino.h>
#include <math.h>

unsigned long previousMillis = 0;
const unsigned long interval = 1000;

int sampleNumber = 0;

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println("\n================================");
    Serial.println(" Embedded AI Agent - Motor Demo");
    Serial.println(" Virtual Sensor Simulation");
    Serial.println("================================");
}

void loop() {
    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= interval) {
        previousMillis = currentMillis;
        sampleNumber++;

        // Simulated normal motor behaviour
        float vibration = 1.2 + 0.15 * sin(sampleNumber * 0.3);
        float temperature = 38.0 + 0.5 * sin(sampleNumber * 0.1);

        // Introduce abnormal behaviour every 15 samples
        if (sampleNumber % 15 >= 10) {
            vibration += 2.5;
            temperature += 8.0;
        }

        Serial.printf(
            "Motor-01 | Sample: %d | Vibration: %.2f mm/s | Temperature: %.1f C\n",
            sampleNumber,
            vibration,
            temperature
        );
    }
}

#include <Arduino.h>
#include <math.h>

// Sampling configuration
const unsigned long SAMPLE_INTERVAL = 1000;
const int WINDOW_SIZE = 5;

// Timing
unsigned long previousMillis = 0;
int sampleNumber = 0;

// Rolling sensor buffers
float vibrationBuffer[WINDOW_SIZE] = {0};
float temperatureBuffer[WINDOW_SIZE] = {0};

int bufferIndex = 0;
int samplesInBuffer = 0;

// Simulated motor sensor values
float vibration = 0;
float temperature = 0;

// Signal processing results
float vibrationAverage = 0;
float vibrationRMS = 0;
float vibrationPeak = 0;
float temperatureAverage = 0;

// Calculate statistics over the current window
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

    vibrationAverage = vibrationSum / samplesInBuffer;

    vibrationRMS = sqrt(
        vibrationSquareSum / samplesInBuffer
    );

    temperatureAverage = temperatureSum / samplesInBuffer;
}

// Generate virtual motor sensor values
void generateSensorData() {
    float baseVibration =
        1.2 + 0.15 * sin(sampleNumber * 0.3);

    float baseTemperature =
        38.0 + 0.5 * sin(sampleNumber * 0.1);

    // Simulate abnormal motor operation
    if (sampleNumber % 15 >= 10) {
        baseVibration += 2.5;
        baseTemperature += 8.0;
    }

    vibration = baseVibration;
    temperature = baseTemperature;
}

// Add new readings to rolling buffers
void updateBuffers() {
    vibrationBuffer[bufferIndex] = vibration;
    temperatureBuffer[bufferIndex] = temperature;

    bufferIndex = (bufferIndex + 1) % WINDOW_SIZE;

    if (samplesInBuffer < WINDOW_SIZE) {
        samplesInBuffer++;
    }
}

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println();
    Serial.println("==================================");
    Serial.println(" Embedded AI Agent");
    Serial.println(" Milestone 3: Signal Processing");
    Serial.println("==================================");
}

void loop() {
    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= SAMPLE_INTERVAL) {
        previousMillis = currentMillis;

        sampleNumber++;

        generateSensorData();
        updateBuffers();
        calculateStatistics();

        Serial.println("----------------------------------");

        Serial.printf(
            "Motor-01 | Sample: %d\n",
            sampleNumber
        );

        Serial.printf(
            "Raw Vibration      : %.2f mm/s\n",
            vibration
        );

        Serial.printf(
            "Raw Temperature    : %.2f C\n",
            temperature
        );

        Serial.printf(
            "Average Vibration  : %.2f mm/s\n",
            vibrationAverage
        );

        Serial.printf(
            "Vibration RMS      : %.2f mm/s\n",
            vibrationRMS
        );

        Serial.printf(
            "Peak Vibration     : %.2f mm/s\n",
            vibrationPeak
        );

        Serial.printf(
            "Average Temperature: %.2f C\n",
            temperatureAverage
        );

        Serial.printf(
            "Window Samples     : %d/%d\n",
            samplesInBuffer,
            WINDOW_SIZE
        );
    }
}


#include <Arduino.h>
#include <math.h>

// ==========================================
// CONFIGURATION
// ==========================================

const unsigned long SAMPLE_INTERVAL = 1000;
const int WINDOW_SIZE = 5;

// Warning thresholds
const float VIBRATION_WARNING = 2.0;
const float TEMPERATURE_WARNING = 42.0;

// Critical thresholds
const float VIBRATION_CRITICAL = 3.5;
const float TEMPERATURE_CRITICAL = 50.0;

// Recovery thresholds (hysteresis)
const float VIBRATION_RECOVERY = 1.8;
const float TEMPERATURE_RECOVERY = 40.0;

// Persistence requirements
const int WARNING_SAMPLES_REQUIRED = 2;
const int CRITICAL_SAMPLES_REQUIRED = 5;
const int RECOVERY_SAMPLES_REQUIRED = 5;

// ==========================================
// GLOBAL VARIABLES
// ==========================================

unsigned long previousMillis = 0;
int sampleNumber = 0;

float vibrationBuffer[WINDOW_SIZE] = {0};
float temperatureBuffer[WINDOW_SIZE] = {0};

int bufferIndex = 0;
int samplesInBuffer = 0;

float vibration = 0;
float temperature = 0;

float vibrationAverage = 0;
float vibrationRMS = 0;
float vibrationPeak = 0;
float temperatureAverage = 0;

// ==========================================
// MOTOR STATE MACHINE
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

// ==========================================
// SENSOR SIMULATION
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
// SIGNAL PROCESSING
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
// STATE NAME
// ==========================================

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
// ANOMALY DETECTION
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
            }
            else if (warningCondition) {
                warningCounter++;

                if (warningCounter >= WARNING_SAMPLES_REQUIRED) {
                    motorState = WARNING;
                    warningCounter = 0;
                    healthyCounter = 0;
                }
            }
            else {
                warningCounter = 0;
            }

            break;

        case WARNING:

            if (criticalCondition) {
                motorState = CRITICAL;
                healthyCounter = 0;
            }
            else if (warningCondition) {
                warningCounter++;

                if (warningCounter >= CRITICAL_SAMPLES_REQUIRED) {
                    motorState = CRITICAL;
                    healthyCounter = 0;
                }
            }
            else if (healthyCondition) {
                warningCounter = 0;
                healthyCounter++;

                if (healthyCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = RECOVERY;
                    recoveryCounter = 0;
                }
            }
            else {
                warningCounter = 0;
                healthyCounter = 0;
            }

            break;

        case CRITICAL:

            warningCounter = 0;

            // Critical state is latched.
            // Do not downgrade directly to WARNING.

            if (healthyCondition) {
                healthyCounter++;

                if (healthyCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = RECOVERY;
                    recoveryCounter = 0;
                }
            }
            else {
                healthyCounter = 0;
            }

            break;

        case RECOVERY:

            if (criticalCondition) {
                motorState = CRITICAL;
                healthyCounter = 0;
                recoveryCounter = 0;
            }
            else if (warningCondition) {
                motorState = WARNING;
                warningCounter = 1;
                healthyCounter = 0;
                recoveryCounter = 0;
            }
            else if (healthyCondition) {
                recoveryCounter++;

                if (recoveryCounter >= RECOVERY_SAMPLES_REQUIRED) {
                    motorState = NORMAL;
                    warningCounter = 0;
                    healthyCounter = 0;
                    recoveryCounter = 0;
                }
            }
            else {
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
        Serial.println();
    }
}


// ==========================================
// SETUP
// ==========================================

void setup() {

    Serial.begin(115200);
    delay(1000);

    Serial.println();
    Serial.println("==================================");
    Serial.println(" Embedded AI Agent");
    Serial.println(" Milestone 4: Anomaly Detection");
    Serial.println("==================================");
}

// ==========================================
// MAIN LOOP
// ==========================================

void loop() {

    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= SAMPLE_INTERVAL) {

        previousMillis = currentMillis;

        sampleNumber++;

        generateSensorData();
        updateBuffers();
        calculateStatistics();
        updateMotorState();

        Serial.println("----------------------------------");

        Serial.printf("Motor-01 | Sample: %d\n", sampleNumber);

        Serial.printf(
            "Raw Vibration: %.2f mm/s\n",
            vibration
        );

        Serial.printf(
            "Raw Temperature: %.2f C\n",
            temperature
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

        Serial.printf(
            "Warning Counter: %d\n",
            warningCounter
        );

        Serial.printf(
            "Healthy Counter: %d\n",
            healthyCounter
        );
    }
}
*/