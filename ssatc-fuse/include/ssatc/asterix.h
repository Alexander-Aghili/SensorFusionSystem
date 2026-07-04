#ifndef SSATC_ASTERIX_H
#define SSATC_ASTERIX_H

#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define SSATC_SAC 25u
#define SSATC_RADAR_SIC_MIN 1u
#define SSATC_RADAR_SIC_MAX 99u
#define SSATC_SDPS_SIC 100u

#define SSATC_CAT048 48u
#define SSATC_CAT062 62u

#define SSATC_DATA_BLOCK_HEADER_OCTETS 3u
#define SSATC_MAX_BLOCK_OCTETS 65535u
#define SSATC_MAX_REPORTS_PER_BLOCK 512u
#define SSATC_MAX_TRACKS_PER_BLOCK 512u

#define SSATC_TOD_LSB_S (1.0 / 128.0)
#define SSATC_TOD_COUNTS_PER_DAY (86400u * 128u)
#define SSATC_RHO_LSB_NM (1.0 / 256.0)
#define SSATC_THETA_LSB_DEG (360.0 / 65536.0)
#define SSATC_FL_LSB (1.0 / 4.0)
#define SSATC_WGS84_LSB_DEG (180.0 / 33554432.0)
#define SSATC_CARTESIAN_LSB_M 0.5
#define SSATC_VELOCITY_LSB_MPS 0.25
#define SSATC_ROCD_LSB_FPM 6.25

#define SSATC_MODE_3A_CODE_MAX 07777u
#define SSATC_MODE_S_ADDRESS_MAX 0xFFFFFFu
#define SSATC_CALLSIGN_CHARS 8u
#define SSATC_FL_QUARTER_MIN (-8192)
#define SSATC_FL_QUARTER_MAX 8191
#define SSATC_BARO_QUARTER_MIN (-16384)
#define SSATC_BARO_QUARTER_MAX 16383
#define SSATC_CARTESIAN_COUNT_MIN (-8388608)
#define SSATC_CARTESIAN_COUNT_MAX 8388607

typedef enum {
    SSATC_OK = 0,
    SSATC_DONE = 1,
    SSATC_ERR_TRUNCATED = -1,
    SSATC_ERR_CATEGORY = -2,
    SSATC_ERR_LENGTH = -3,
    SSATC_ERR_MISSING_MANDATORY_ITEM = -4,
    SSATC_ERR_UNSUPPORTED_ITEM = -5,
    SSATC_ERR_VALUE_RANGE = -6,
    SSATC_ERR_BUFFER_FULL = -7
} ssatc_status;

typedef enum {
    SSATC_TYP_NO_DETECTION = 0,
    SSATC_TYP_PSR = 1,
    SSATC_TYP_SSR = 2,
    SSATC_TYP_SSR_PSR = 3,
    SSATC_TYP_MODE_S_ALL_CALL = 4,
    SSATC_TYP_MODE_S_ROLL_CALL = 5,
    SSATC_TYP_MODE_S_ALL_CALL_PSR = 6,
    SSATC_TYP_MODE_S_ROLL_CALL_PSR = 7
} ssatc_report_type;

typedef enum {
    SSATC_ALTITUDE_SOURCE_NONE = 0,
    SSATC_ALTITUDE_SOURCE_GNSS = 1,
    SSATC_ALTITUDE_SOURCE_3D_RADAR = 2,
    SSATC_ALTITUDE_SOURCE_TRIANGULATION = 3,
    SSATC_ALTITUDE_SOURCE_COVERAGE = 4,
    SSATC_ALTITUDE_SOURCE_SPEED_TABLE = 5,
    SSATC_ALTITUDE_SOURCE_DEFAULT_HEIGHT = 6,
    SSATC_ALTITUDE_SOURCE_MULTILATERATION = 7
} ssatc_altitude_source;

typedef enum {
    SSATC_STI_DOWNLINKED = 0,
    SSATC_STI_CALLSIGN_NOT_DOWNLINKED = 1,
    SSATC_STI_REGISTRATION_DOWNLINKED = 2,
    SSATC_STI_INVALID = 3
} ssatc_target_id_source;

typedef struct {
    uint8_t sac;
    uint8_t sic;
    uint32_t tod_128s;
    uint8_t report_type;
    bool simulated;
    bool spi;
    bool fixed_transponder;
    uint16_t rho_256nm;
    uint16_t theta_65536;
    bool has_mode_3a;
    bool mode_3a_validated;
    bool mode_3a_garbled;
    bool mode_3a_smoothed;
    uint16_t mode_3a_code;
    bool has_flight_level;
    bool flight_level_validated;
    bool flight_level_garbled;
    int16_t flight_level_quarter_fl;
    bool has_aircraft_address;
    uint32_t aircraft_address;
    bool has_callsign;
    char callsign[SSATC_CALLSIGN_CHARS + 1u];
} ssatc_cat048_report;

typedef struct {
    uint8_t sac;
    uint8_t sic;
    uint8_t service_id;
    uint32_t tod_128s;
    int32_t latitude_wgs84;
    int32_t longitude_wgs84;
    int32_t x_halfm;
    int32_t y_halfm;
    int16_t vx_quartermps;
    int16_t vy_quartermps;
    uint16_t track_number;
    bool monosensor;
    bool spi;
    bool geometric_altitude_more_reliable;
    uint8_t altitude_source;
    bool confirmed;
    bool has_mode_3a;
    bool mode_3a_validated;
    bool mode_3a_garbled;
    bool mode_3a_changed;
    uint16_t mode_3a_code;
    bool has_callsign;
    uint8_t callsign_source;
    char callsign[SSATC_CALLSIGN_CHARS + 1u];
    bool has_measured_flight_level;
    int16_t measured_flight_level_quarter_fl;
    bool has_barometric_altitude;
    bool qnh_corrected;
    int16_t barometric_altitude_quarter_fl;
    bool has_rocd;
    int16_t rocd_625fpm;
} ssatc_cat062_track;

typedef struct {
    const uint8_t *block;
    size_t block_octets;
    size_t cursor;
} ssatc_cat048_reader;

ssatc_status ssatc_cat048_reader_init(ssatc_cat048_reader *reader,
                                      const uint8_t *block,
                                      size_t block_octets);

ssatc_status ssatc_cat048_next(ssatc_cat048_reader *reader,
                               ssatc_cat048_report *report);

ssatc_status ssatc_cat062_encode(const ssatc_cat062_track *tracks,
                                 size_t track_count,
                                 uint8_t *out,
                                 size_t out_capacity,
                                 size_t *out_octets);

static inline double ssatc_tod_seconds(uint32_t tod_128s)
{
    return (double)tod_128s * SSATC_TOD_LSB_S;
}

static inline double ssatc_rho_nm(uint16_t rho_256nm)
{
    return (double)rho_256nm * SSATC_RHO_LSB_NM;
}

static inline double ssatc_theta_deg(uint16_t theta_65536)
{
    return (double)theta_65536 * SSATC_THETA_LSB_DEG;
}

static inline double ssatc_flight_level(int16_t quarter_fl)
{
    return (double)quarter_fl * SSATC_FL_LSB;
}

static inline double ssatc_wgs84_deg(int32_t counts)
{
    return (double)counts * SSATC_WGS84_LSB_DEG;
}

static inline double ssatc_cartesian_m(int32_t halfm)
{
    return (double)halfm * SSATC_CARTESIAN_LSB_M;
}

static inline double ssatc_velocity_mps(int16_t quartermps)
{
    return (double)quartermps * SSATC_VELOCITY_LSB_MPS;
}

static inline double ssatc_rocd_fpm(int16_t rocd_625fpm)
{
    return (double)rocd_625fpm * SSATC_ROCD_LSB_FPM;
}

static inline uint32_t ssatc_tod_counts(double seconds)
{
    return (uint32_t)rint(seconds / SSATC_TOD_LSB_S)
        % SSATC_TOD_COUNTS_PER_DAY;
}

static inline int32_t ssatc_wgs84_counts(double degrees)
{
    return (int32_t)rint(degrees / SSATC_WGS84_LSB_DEG);
}

static inline int32_t ssatc_cartesian_counts(double meters)
{
    return (int32_t)rint(meters / SSATC_CARTESIAN_LSB_M);
}

static inline int16_t ssatc_velocity_counts(double mps)
{
    return (int16_t)rint(mps / SSATC_VELOCITY_LSB_MPS);
}

static inline int16_t ssatc_quarter_fl_counts(double flight_level)
{
    return (int16_t)rint(flight_level / SSATC_FL_LSB);
}

static inline int16_t ssatc_rocd_counts(double fpm)
{
    return (int16_t)rint(fpm / SSATC_ROCD_LSB_FPM);
}

#endif
