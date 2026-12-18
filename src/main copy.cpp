/*
#include <Arduino.h>

unsigned long previousMillis = 0;
const unsigned long interval = 1000;

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println("\n==============================");
    Serial.println(" Embedded AI Agent Simulator");
    Serial.println(" Device: ESP32");
    Serial.println("==============================");
}

void loop() {
    unsigned long currentMillis = millis();

    if (currentMillis - previousMillis >= interval) {
        previousMillis = currentMillis;

        // Initial virtual sensor values
        float vibration = 1.2;
        float temperature = 38.0;

        Serial.printf(
            "Motor-01 | Vibration: %.2f mm/s | Temperature: %.1f C\n",
            vibration,
            temperature
        );
    }
}
    */
