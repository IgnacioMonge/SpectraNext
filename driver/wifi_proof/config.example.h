/* Copy to driver/build/wifi_proof_config.h and edit for an owned test AP.
   This opt-in TAP contains these credentials. Keep it out of public resources.
   All-zero BSSID lets the firmware choose an AP matching the SSID. */
static const struct spxwifi_credentials wifi_proof_credentials = {
    "OWN_TEST_AP", "", {0}
};
