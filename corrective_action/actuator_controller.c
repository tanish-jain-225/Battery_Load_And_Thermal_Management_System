/*
 * AI-Driven Battery Load and Thermal Stress Monitoring and Correction System
 * Corrective Action Controller - Autonomous Actuation
 *
 * Purpose:
 * - Execute corrective actions based on thermal stress predictions
 * - Control PWM fan speed for cooling system
 * - Manage load reduction relays
 * - Trip emergency cutoff relays if critical threshold exceeded
 *
 * Actions:
 * 1. COOLING_FAN_PWM: Adjust fan speed (0-100%)
 * 2. LOAD_REDUCTION: Shed non-critical loads
 * 3. EMERGENCY_TRIP: Disconnect battery on critical thermal event
 *
 * Integration:
 * - Read control actions from MongoDB via edge processor
 * - Communicate with STM32 via UART/CAN
 * - Provide feedback on actuation success/failure
 */

#include <stdbool.h>
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(__has_include)
#if __has_include(<bson/bcon.h>) && __has_include(<bson/bson.h>) && __has_include(<mongoc/mongoc.h>)
#define HAS_MONGOC 1
#endif
#endif

#ifndef HAS_MONGOC
#define HAS_MONGOC 0
#endif

#if HAS_MONGOC
#include <bson/bcon.h>
#include <bson/bson.h>
#include <mongoc/mongoc.h>
#endif

#ifdef _WIN32
#include <windows.h>
static void sleep_seconds(double seconds)
{
    if (seconds < 0)
    {
        seconds = 0;
    }
    DWORD ms = (DWORD)(seconds * 1000.0);
    Sleep(ms);
}
#else
#include <time.h>
static void sleep_seconds(double seconds)
{
    if (seconds < 0)
    {
        seconds = 0;
    }
    struct timespec ts;
    ts.tv_sec = (time_t)seconds;
    ts.tv_nsec = (long)((seconds - (double)ts.tv_sec) * 1000000000.0);
    nanosleep(&ts, NULL);
}
#endif

#define ACTION_STR_MAX 64
#define RAW_REF_MAX 128

typedef struct
{
    char action[ACTION_STR_MAX];
    int load_reduction_pct;
    int cooling_fan_pwm_pct;
    bool relay_trip;
    char raw_ref_id[RAW_REF_MAX];
    bool valid;
} control_action_t;

static char *trim_inplace(char *s)
{
    char *start = s;
    char *end = NULL;

    while (*start != '\0' && isspace((unsigned char)*start))
    {
        start++;
    }

    if (*start == '\0')
    {
        return start;
    }

    end = start + strlen(start) - 1;
    while (end > start && isspace((unsigned char)*end))
    {
        *end = '\0';
        end--;
    }

    return start;
}

static void set_env_var(const char *key, const char *value)
{
#ifdef _WIN32
    _putenv_s(key, value);
#else
    setenv(key, value, 1);
#endif
}

static void load_dotenv_file(const char *path)
{
    FILE *fp = fopen(path, "r");
    if (fp == NULL)
    {
        return;
    }

    char line[1024];
    while (fgets(line, sizeof(line), fp) != NULL)
    {
        char *eq = NULL;
        char *key = NULL;
        char *value = NULL;

        key = trim_inplace(line);
        if (key[0] == '\0' || key[0] == '#')
        {
            continue;
        }

        eq = strchr(key, '=');
        if (eq == NULL)
        {
            continue;
        }

        *eq = '\0';
        value = trim_inplace(eq + 1);
        key = trim_inplace(key);

        if (key[0] == '\0')
        {
            continue;
        }

        if (value[0] == '"')
        {
            size_t len = strlen(value);
            if (len >= 2 && value[len - 1] == '"')
            {
                value[len - 1] = '\0';
                value++;
            }
        }

        set_env_var(key, value);
    }

    fclose(fp);
}

static const char *env_or_default(const char *key, const char *default_value)
{
    const char *value = getenv(key);
    if (value == NULL || value[0] == '\0')
    {
        return default_value;
    }
    return value;
}

static double env_double_or_default(const char *key, double default_value)
{
    const char *value = getenv(key);
    if (value == NULL || value[0] == '\0')
    {
        return default_value;
    }
    char *endptr = NULL;
    double parsed = strtod(value, &endptr);
    if (endptr == value)
    {
        return default_value;
    }
    return parsed;
}

#if HAS_MONGOC
static int get_int_from_bson(const bson_t *doc, const char *field, int default_value)
{
    bson_iter_t iter;
    if (!bson_iter_init_find(&iter, doc, field))
    {
        return default_value;
    }

    if (BSON_ITER_HOLDS_INT32(&iter))
    {
        return bson_iter_int32(&iter);
    }
    if (BSON_ITER_HOLDS_INT64(&iter))
    {
        return (int)bson_iter_int64(&iter);
    }
    if (BSON_ITER_HOLDS_DOUBLE(&iter))
    {
        return (int)bson_iter_double(&iter);
    }

    return default_value;
}

static bool get_bool_from_bson(const bson_t *doc, const char *field, bool default_value)
{
    bson_iter_t iter;
    if (!bson_iter_init_find(&iter, doc, field))
    {
        return default_value;
    }

    if (BSON_ITER_HOLDS_BOOL(&iter))
    {
        return bson_iter_bool(&iter);
    }

    return default_value;
}

static void copy_utf8_field(const bson_t *doc, const char *field, char *out, size_t out_size)
{
    bson_iter_t iter;
    const char *value = NULL;
    uint32_t len = 0;

    out[0] = '\0';
    if (!bson_iter_init_find(&iter, doc, field))
    {
        return;
    }
    if (!BSON_ITER_HOLDS_UTF8(&iter))
    {
        return;
    }

    value = bson_iter_utf8(&iter, &len);
    if (value == NULL)
    {
        return;
    }

    size_t copy_len = len < (out_size - 1) ? len : (out_size - 1);
    memcpy(out, value, copy_len);
    out[copy_len] = '\0';
}
#endif

#if HAS_MONGOC

static void derive_action_from_risk_class(const char *risk_class, control_action_t *out)
{
    if (risk_class == NULL)
    {
        strcpy(out->action, "normal");
        out->load_reduction_pct = 0;
        out->cooling_fan_pwm_pct = 0;
        out->relay_trip = false;
        out->valid = true;
        return;
    }

    if (strcmp(risk_class, "Alarm") == 0)
    {
        strcpy(out->action, "critical_shutdown");
        out->load_reduction_pct = 100;
        out->cooling_fan_pwm_pct = 100;
        out->relay_trip = true;
        out->valid = true;
        return;
    }

    if (strcmp(risk_class, "Warning") == 0)
    {
        strcpy(out->action, "aggressive_cooling_and_derate");
        out->load_reduction_pct = 40;
        out->cooling_fan_pwm_pct = 80;
        out->relay_trip = false;
        out->valid = true;
        return;
    }

    strcpy(out->action, "normal");
    out->load_reduction_pct = 0;
    out->cooling_fan_pwm_pct = 0;
    out->relay_trip = false;
    out->valid = true;
}

static bool read_latest_control_action(mongoc_collection_t *collection, control_action_t *out)
{
    bson_t filter;
    bson_t *opts = NULL;
    mongoc_cursor_t *cursor = NULL;
    const bson_t *doc = NULL;

    memset(out, 0, sizeof(*out));
    strcpy(out->action, "normal");
    out->load_reduction_pct = 0;
    out->cooling_fan_pwm_pct = 0;
    out->relay_trip = false;
    out->valid = false;

    bson_init(&filter);
    opts = BCON_NEW("sort", "{", "predicted_at_utc", BCON_INT32(-1), "}", "limit", BCON_INT64(1));

    cursor = mongoc_collection_find_with_opts(collection, &filter, opts, NULL);

    if (mongoc_cursor_next(cursor, &doc))
    {
        bson_iter_t iter;
        const uint8_t *buf = NULL;
        uint32_t len = 0;

        if (bson_iter_init_find(&iter, doc, "raw_ref_id") && BSON_ITER_HOLDS_UTF8(&iter))
        {
            const char *raw_ref = bson_iter_utf8(&iter, NULL);
            if (raw_ref != NULL)
            {
                snprintf(out->raw_ref_id, sizeof(out->raw_ref_id), "%s", raw_ref);
            }
        }

        if (bson_iter_init_find(&iter, doc, "primary_action") && BSON_ITER_HOLDS_UTF8(&iter))
        {
            copy_utf8_field(doc, "primary_action", out->action, sizeof(out->action));
            out->load_reduction_pct = get_int_from_bson(doc, "load_reduction_pct", 0);
            out->cooling_fan_pwm_pct = get_int_from_bson(doc, "cooling_fan_pwm_pct", 0);
            out->relay_trip = get_bool_from_bson(doc, "relay_trip", false);
            out->valid = true;
        }

        if (!out->valid && bson_iter_init_find(&iter, doc, "ml_output") && BSON_ITER_HOLDS_DOCUMENT(&iter))
        {
            bson_t ml_doc;
            char risk_class[ACTION_STR_MAX] = {0};
            bson_iter_document(&iter, &len, &buf);
            if (bson_init_static(&ml_doc, buf, len))
            {
                copy_utf8_field(&ml_doc, "risk_class", risk_class, sizeof(risk_class));
                derive_action_from_risk_class(risk_class, out);
            }
        }
    }

    if (cursor != NULL)
    {
        bson_error_t error;
        if (mongoc_cursor_error(cursor, &error))
        {
            fprintf(stderr, "Mongo cursor error: %s\n", error.message);
        }
    }

    if (cursor != NULL)
    {
        mongoc_cursor_destroy(cursor);
    }
    bson_destroy(&filter);
    if (opts != NULL)
    {
        bson_destroy(opts);
    }

    return out->valid;
}
#endif

/*
 * Hardware abstraction layer.
 * Replace these with your real GPIO/PWM/relay driver calls.
 */
static void set_relay_trip(bool trip)
{
    printf("[ACTUATOR] relay_trip=%s\n", trip ? "true" : "false");
}

static void set_cooling_fan_pwm(int pwm_pct)
{
    if (pwm_pct < 0)
    {
        pwm_pct = 0;
    }
    if (pwm_pct > 100)
    {
        pwm_pct = 100;
    }
    printf("[ACTUATOR] cooling_fan_pwm_pct=%d\n", pwm_pct);
}

static void set_load_derate(int reduction_pct)
{
    if (reduction_pct < 0)
    {
        reduction_pct = 0;
    }
    if (reduction_pct > 100)
    {
        reduction_pct = 100;
    }
    printf("[ACTUATOR] load_reduction_pct=%d\n", reduction_pct);
}

static void apply_control_action(const control_action_t *action)
{
    printf("[CONTROL] action=%s raw_ref_id=%s\n", action->action, action->raw_ref_id);
    set_relay_trip(action->relay_trip);
    set_cooling_fan_pwm(action->cooling_fan_pwm_pct);
    set_load_derate(action->load_reduction_pct);
}

int main(void)
{
#if !HAS_MONGOC
    fprintf(
        stderr,
        "MongoDB C driver headers were not found. Install libmongoc/libbson dev packages to enable corrective_action runtime.\n");
    return 1;
#else
    /* Load .env from current working directory when available. */
    load_dotenv_file(".env");

    const char *mongo_uri = env_or_default("MONGO_URI", "mongodb://localhost:27017/");
    const char *database_name = env_or_default("DATABASE_NAME", "ev_battery_monitoring");
    const char *correction_collection = env_or_default("CORRECTION_COLLECTION", "edge_correction");
    double poll_sec = env_double_or_default("ACTION_POLL_SEC", 1.0);

    mongoc_client_t *client = NULL;
    mongoc_collection_t *collection = NULL;
    bson_error_t error;
    char last_raw_ref[RAW_REF_MAX] = {0};

    mongoc_init();

    client = mongoc_client_new(mongo_uri);
    if (client == NULL)
    {
        fprintf(stderr, "Failed to create MongoDB client. Check MONGO_URI.\n");
        mongoc_cleanup();
        return 1;
    }

    if (!mongoc_client_command_simple(client, "admin", BCON_NEW("ping", BCON_INT32(1)), NULL, NULL, &error))
    {
        fprintf(stderr, "Failed to connect to MongoDB: %s\n", error.message);
        mongoc_client_destroy(client);
        mongoc_cleanup();
        return 1;
    }

    collection = mongoc_client_get_collection(client, database_name, correction_collection);

    printf("Corrective action controller started\n");
    printf("MongoDB: %s\n", mongo_uri);
    printf("Database: %s\n", database_name);
    printf("Correction collection: %s\n", correction_collection);
    printf("Poll interval: %.2f sec\n", poll_sec);

    while (true)
    {
        control_action_t action;
        bool found = read_latest_control_action(collection, &action);

        if (!found)
        {
            sleep_seconds(poll_sec);
            continue;
        }

        if (action.raw_ref_id[0] == '\0')
        {
            sleep_seconds(poll_sec);
            continue;
        }

        if (strncmp(last_raw_ref, action.raw_ref_id, sizeof(last_raw_ref)) != 0)
        {
            apply_control_action(&action);
            snprintf(last_raw_ref, sizeof(last_raw_ref), "%s", action.raw_ref_id);
        }

        sleep_seconds(poll_sec);
    }

    mongoc_collection_destroy(collection);
    mongoc_client_destroy(client);
    mongoc_cleanup();
    return 0;
#endif
}
