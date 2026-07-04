# ssatc — Surveillance Simulation for ATC

A multi-radar simulation of the radar-surveillance side of US air
traffic control, split across two artifacts:

- **Stone Soup fork** (Python) — extends
  [Stone Soup](https://github.com/dstl/Stone-Soup) with a real-world
  ADS-B ground-truth source, a configurable multi-site radar model
  with realistic physics, and a reference tracker. Produces a documented
  detection stream and a reference track stream.

- **ssatc-fuse** (C) — standalone, statically-bounded fusion engine
  that consumes the detection stream, runs an EKF/GNN multi-target
  tracker, and produces a track stream. Built for verification: IKOS
  analysis, gcov coverage, behavioural equivalence to the Python
  reference within tolerance.

The split cuts at the same boundary real ATC does: a Surveillance Data
Processor takes plot reports from radars and produces tracks. We do the
same. Python handles the messy data-ingestion and physics-simulation
work where iteration matters; C handles the deterministic, bounded-
memory tracker where verification claims matter.

## Approach

A tracker is only as meaningful as its ground truth. ADS-B is the
cleanest ground truth available outside operational FAA data: aircraft
broadcast their own GPS-derived position, velocity, identity, and
altitude at ~1 Hz over 1090 MHz. The signal is in the clear, the
format is documented, and volunteer aggregator networks expose it via
HTTP APIs.

Treating ADS-B reports as truth, the pipeline writes itself. Project
each aircraft into each simulated radar's polar frame, apply per-radar
physics (range gate, 4/3-Earth horizon, terrain shadowing, detection
probability, range/azimuth noise, MDV dropout, clutter), feed the
resulting detections into a tracker, compare the tracker's recovered
state against the ADS-B input. Stone Soup uses this exact pattern for
its OpenSky demo, so its existing abstractions fit cleanly.

## Architecture

```
   ADS-B aggregator (adsb.lol, OpenSky, recorded file)
                       │
                       ▼
   ┌──────────────────────────────────────────────────────┐
   │ Stone Soup fork                                      │
   │                                                      │
   │   AdsbLolGroundTruthReader                           │
   │        │                                             │
   │        ▼ GroundTruthPath                             │
   │   PsrSsrSensor instances (per site) loaded from YAML │
   │     consume pluggable physics:                       │
   │       • horizon (4/3-Earth + DEM)                    │
   │       • Pd (range-dependent)                         │
   │       • clutter (uniform + bearing-sector)           │
   │       • MDV (tangential dropout)                     │
   │        │                                             │
   │        ▼ Detection                                   │
   │        ├──► DetectionJsonlWriter ──┐                 │
   │        │                           │                 │
   │        ▼                           │                 │
   │   Reference tracker (Stone Soup EKF/GNN/lifecycle)   │
   │        │                           │                 │
   │        ▼ Track                     │                 │
   │   TrackJsonlWriter ────────────────┼─────────┐       │
   └────────────────────────────────────┼─────────┼───────┘
                                        │         │
                          detections.jsonl   reference_tracks.jsonl
                                        │         │
                                        ▼         │
            ┌───────────────────────────────────┐ │
            │ ssatc-fuse (C, standalone)        │ │
            │   reads detection JSONL,          │ │
            │   runs EKF+GNN+lifecycle,         │ │
            │   produces track JSONL.           │ │
            │   IKOS-verified, gcov >95%.       │ │
            └──────────────────┬────────────────┘ │
                               │                  │
                       c_tracks.jsonl             │
                               │                  │
                               ▼                  ▼
                       ┌───────────────────────────────┐
                       │  Verification harness         │
                       │  per-track RMS, swap rate     │
                       │  between C and reference      │
                       └───────────────────────────────┘
```

## Quick start

```bash
# 1. Stone Soup fork — our extensions live here. Editable install so
#    changes are picked up without reinstalling.
git clone https://github.com/<your-fork>/Stone-Soup.git
cd Stone-Soup && pip install -e . && cd ..

# 2. ssatc-fuse — standalone C fusion engine.
git clone https://github.com/<your-fork>/ssatc-fuse.git
cd ssatc-fuse && make && cd ..
```

Typical usage:

```bash
# Run a scenario. Stone Soup ingests ADS-B, simulates radars, writes
# detection JSONL + reference track JSONL.
python -m stonesoup.ssatc.run --scenario bay_area

# Feed the detection stream to the C fusion engine.
./ssatc-fuse/bin/ssatc-fuse < output/detections.jsonl > output/c_tracks.jsonl

# Or stream end-to-end without intermediate files.
python -m stonesoup.ssatc.run --scenario bay_area --stdout-detections \
   | ./ssatc-fuse/bin/ssatc-fuse > output/c_tracks.jsonl

# Compare C output against the Stone Soup reference.
python -m stonesoup.ssatc.compare \
   output/c_tracks.jsonl output/reference_tracks.jsonl
```

## Stone Soup fork — what goes where

Two conventions:

- Things that **extend** Stone Soup's abstractions go in their natural
  Stone Soup locations (`stonesoup/reader/`, `stonesoup/sensor/`,
  `stonesoup/writer/`). They're generic and would plausibly be
  upstreamed to `dstl/Stone-Soup`.
- Things that **use** Stone Soup for this specific project go under
  `stonesoup/ssatc/`. Project-specific scenario data, orchestration,
  and CLI.

```
Stone-Soup/stonesoup/
    reader/
        adsblol.py                # adsb.lol Detection + GroundTruth readers
    sensor/radar/
        ssatc_psr_ssr.py          # dual-modality radar (one site, PSR + SSR)
        physics/
            horizon.py            # 4/3-Earth horizon + optional DEM raycast
            pd_models.py          # constant / 1/R^4 / SSR-with-cliff
            clutter.py            # uniform Poisson + bearing-sector
            mdv.py                # tangential-velocity dropout (PSR only)
    writer/
        detection_jsonl.py        # the wire format consumed by ssatc-fuse
        track_jsonl.py            # reference track output
    ssatc/                        # project-specific subpackage
        scenarios/
            bay_area.yaml         # top-level scenario (composes the rest)
            bay_area_radars.json  # per-site equipment parameters (12 sites)
            bay_area_terrain.npz  # cached SRTM DEM raster
            bay_area_clutter.json # hand-authored per-site clutter maps
        loader.py                 # YAML/JSON → Sensor instances
        runner.py                 # scenario orchestration
        compare.py                # C-vs-reference comparison harness
        __main__.py               # `python -m stonesoup.ssatc.run`
```

Each physics component is a pluggable strategy that `PsrSsrSensor`
consumes, matching Stone Soup's existing pattern of composing trackers
from predictors / updaters / hypothesisers.

## The detection stream (wire format)

JSONL, one record per line, UTF-8 text. The contract between Python
and C.

**Detection record** (Stone Soup → ssatc-fuse):

```json
{"v":1,"t_us":1718142000412000,"site":"MtTam_ARSR4","modality":"SSR",
 "radar_type":"ARSR","sensor_lat_deg":37.92389,"sensor_lon_deg":-122.59694,
 "sensor_amsl_m":804,"az_rad":1.4521,"range_m":48230.5,
 "sigma_az_rad":0.0012,"sigma_r_m":40.0,"alt_m":10580.0,
 "mode_a":"1234","icao24":"abc123","truth_id":"abc123"}
```

Clutter records have the same shape with `mode_a`, `icao24`, and
`truth_id` absent — the C engine does not know it is clutter, which
is correct.

**Track record** (ssatc-fuse → consumer):

```json
{"v":1,"t_us":1718142000500000,"track_id":42,"state":"confirmed",
 "lat_deg":37.701,"lon_deg":-122.382,"alt_m":10550.0,
 "v_north_mps":215.3,"v_east_mps":-12.4,"v_up_mps":0.5,
 "cov_trace":85432.1,"n_updates":87,"last_modality":"SSR",
 "mode_a":"1234","icao24":"abc123"}
```

Timestamps are microseconds since Unix epoch (`t_us`). JSONL is
deliberately simple — easy to inspect with `jq`, easy to record and
replay, language-neutral. Migration to a binary format (protobuf,
flatbuffers) is a localized change on both sides if throughput ever
becomes the bottleneck.

Three transport options:

1. **File on disk** — Python produces, C reads. Used for development
   and verification regression.
2. **Pipe via stdout** — `python -m … | ./ssatc-fuse > tracks.jsonl`.
   Streaming, deterministic, no networking.
3. **TCP** — deferred until live demo matters.

## Scenario configuration (YAML)

A scenario is one YAML file referencing the radar-site JSON, the
truth source, the physics choices, the tracker, and the output
writers. Stone Soup's `serialise.py` handles `!stonesoup.<class>`
tags natively.

```yaml
# stonesoup/ssatc/scenarios/bay_area.yaml
name: bay_area
description: NorCal radar network, adsb.lol live truth

ref_origin:
  name: KSFO
  lat_deg:  37.6213
  lon_deg: -122.3790

ground_truth:
  reader: !stonesoup.reader.adsblol.AdsbLolGroundTruthReader
    center_lat: 37.6213
    center_lon: -122.3790
    radius_nm:  150
    timestep: !timedelta {seconds: 10}

sensors_config: bay_area_radars.json   # the per-site equipment block

physics:
  horizon:
    model: four_thirds_earth_with_dem
    dem_cache: bay_area_terrain.npz
  pd:
    psr: !stonesoup.sensor.radar.physics.pd_models.InverseFourthPowerPd
      reference_range_nm: 100
      reference_pd: 0.85
    ssr: !stonesoup.sensor.radar.physics.pd_models.InverseSquarePd
      reference_range_nm: 60
      reference_pd: 0.96
      cliff_at_max: true
  mdv:
    psr_threshold_mps: 25.0
  clutter:
    map: bay_area_clutter.json
  refraction:
    k_factor: 1.333

tracker:
  reference: !stonesoup.ssatc.SsatcReferenceTracker
    process_noise: 0.5
    initiator_min_points: 4
    deleter_cov_trace_thresh: 5.0e6

output:
  detections:
    writer: !stonesoup.writer.detection_jsonl.DetectionJsonlWriter
    path: ./output/detections.jsonl
  tracks:
    writer: !stonesoup.writer.track_jsonl.TrackJsonlWriter
    path:  ./output/reference_tracks.jsonl
```

YAML for the scenario (free-form, supports inclusion, supports
Stone Soup's class tags). JSON for the per-site radar block (rigid
schema, validates cleanly, embeds inside the YAML by file reference).

## Radar sites — Bay Area / ZOA / NorCal

The 12 sites in `bay_area_radars.json`:

| Site | Type | Equipment | Lat | Lon | Antenna AMSL |
|---|---|---|---|---|---|
| RainbowRidge_ARSR4 | ARSR | ARSR-4 (1995) | 40.394 | -124.166 | 1100 m |
| MtTam_ARSR4 | ARSR | ARSR-4 in legacy tower | 37.924 | -122.597 | 804 m |
| PasoRobles_ARSR4 | ARSR | ARSR-4 on Black Mountain | 35.395 | -120.354 | 1108 m |
| BattleMtn_CARSR | ARSR | CARSR (rebuilt 2023) | 40.444 | -116.969 | 2718 m |
| SFO_ASR9 | ASR_9 | ASR-9 | 37.621 | -122.379 | 14 m |
| OAK_ASR9 | ASR_9 | ASR-9 (RW29) | 37.721 | -122.221 | 13 m |
| NUQ_ASR9_backup | ASR_9 | ASR-9 (Moffett, NCT backup) | 37.416 | -122.049 | 20 m |
| SJC_ASR9 | ASR_9 | ASR-9 | 37.363 | -121.929 | 29 m |
| SMF_ASR9 | ASR_9 | ASR-9 | 38.695 | -121.591 | 18 m |
| RNO_ASR11 | ASR_11 | ASR-11 (high airport) | 39.499 | -119.768 | 1356 m |
| OAR_ASR11 | ASR_11 | ASR-11 remoted to KMRY | 36.682 | -121.762 | 52 m |
| SUU_ASR11 | ASR_11 | DASR (Travis AFB) | 38.263 | -121.928 | 29 m |

The JSON declares three reusable site-type templates (ARSR, ASR_9,
ASR_11) with default per-modality parameters (max range, P_d,
range/bearing noise, scan period, clutter rate, altitude noise for
3D radars). Site instances reference a template and supply
coordinates, antenna height, and optional per-modality overrides.

```jsonc
"ARSR": {
  "psr_is_3d": true,                    // ARSR-4 has 3D PSR; CARSR doesn't
  "default_psr": {
    "max_range_nm":            250.0,
    "p_detection":               0.80,
    "range_noise_sigma_m":      80.0,   // derived from 2us pulse
    "bearing_noise_sigma_deg":   0.20,  // from 1.25 deg beamwidth
    "altitude_noise_sigma_m":  300.0,   // 3D PSR altitude is rough
    "clutter_rate_per_scan":     8.0
  },
  "default_ssr": {                      // ATCBI-6M / Mode S monopulse
    "max_range_nm":            250.0,
    "p_detection":               0.95,
    "range_noise_sigma_m":      40.0,
    "bearing_noise_sigma_deg":   0.07,  // monopulse, very tight
    "altitude_noise_sigma_m":   30.0,
    "clutter_rate_per_scan":     0.5
  },
  "default_scan_period_s": 12.0          // 5 RPM
}
```

The C ARSR is 250 NM Long-Range. ASR-9 (1986 Westinghouse) and ASR-11
(1998 Raytheon DASR) follow the same shape with different parameters —
60 NM PSR, faster 4.8 s scan, narrower beam, no altitude on the PSR
side. ASR-11 specifically gets the longer SSR range (120 NM) per its
public spec.

## Numbers — honest caveats

- **Site coordinates.** Public, FAA-documented. From Wikipedia,
  FortWiki, Radomes.org, FAA chart supplements.
- **Antenna heights.** Site elevations are USGS-precise. Antenna AGL
  is a public estimate (FAA doesn't publish detailed tower heights):
  ~10 m for terminal radars on standard towers, ~18 m for ARSR
  pedestal towers. Could be off by 10-30%.
- **Per-modality P_d, noise, clutter rate.** Derived from public
  equipment specs (pulse width → range resolution → range sigma,
  beamwidth → bearing sigma). Order-of-magnitude correct, not
  classified-grade exact.
- **Clutter model.** Uniform Poisson in (bearing, range) by default.
  Real clutter concentrates around terrain/structures/weather;
  `bay_area_clutter.json` will hand-author the worst sectors for
  the demo when M3 of the physics work lands.
- **Terrain shadowing.** Line-of-sight via DEM ray-cast (SRTM
  1-arc-second). No atmospheric ducting or anomalous propagation.
  Refraction handled via configurable k-factor (default 4/3).
- **Reference tracker.** 2D pre-physics-M3 (`[x, vx, y, vy]`); 3D once
  altitude measurements from SSR Mode C and ARSR 3D PSR are wired
  through.

## ssatc-fuse (C engine)

Standalone C program. No dependency on Stone Soup or Python. Reads
detection JSONL on stdin or from a file; writes track JSONL on stdout.

### Algorithms

- **EKF** state `[x, vx, y, vy, z, vz]` with hand-coded fixed-size
  matrix routines. No LAPACK — IKOS sees every operation.
- **Mahalanobis gating** with chi-square threshold at 99% confidence
  for the measurement dimensionality.
- **Global Nearest Neighbour** association via the auction algorithm.
  Bounded, deterministic, no recursion.
- **Multi-hit initiator** (3-of-5 confirmation default).
- **Covariance-trace deleter**.

### Constraints

- C17. `-Wall -Wextra -Wpedantic`. `-fsanitize=undefined` during
  development.
- No dynamic allocation after init. Hard-bounded via
  `#define MAX_TRACKS`, `MAX_DETECTIONS_PER_CYCLE`, `MAX_HYPOTHESES`.
- All loops bounded statically or proven bounded at runtime.
- Single-threaded.
- Floating-point determinism: no `-ffast-math`, no fused multiply-add
  unless documented.

### Verification

- **IKOS** for absence of run-time errors (buffer overflow, integer
  overflow, division by zero, null deref, uninitialized read).
  Target: zero unresolved warnings.
- **gcov** for statement + decision coverage. Target: >95%.
- **Behavioural equivalence**: run a seeded scenario through both
  the Stone Soup reference tracker and the C engine; compare per-
  track RMS position error. Target: difference < 1 m across all
  scenarios in the regression suite.

## Roadmap

Organized by where the work lives. The two artifacts can progress in
parallel once the wire format is locked (Stone Soup fork M5).

### Stone Soup fork

| M | Scope | Effort |
|---|---|---|
| M1 | adsb.lol reader (done). `stonesoup/reader/adsblol.py`. | ✓ |
| M2 | `PsrSsrSensor` dual-modality sensor in `sensor/radar/`. | 3-4 days |
| M3 | Pluggable physics: `horizon.py`, `pd_models.py`, `clutter.py`, `mdv.py`. SRTM DEM loader, ray-cast LOS check. | 1 week |
| M4 | Mode-A correlation hook in associator (generic, upstreamable). | 2-3 days |
| M5 | `DetectionJsonlWriter` + `TrackJsonlWriter`. Wire format v1.0 spec doc. | 2 days |
| M6 | `stonesoup/ssatc/` subpackage: scenario YAML loader, runner, CLI, compare harness. Port Bay Area JSON. | 3-4 days |
| M7 | Reference tracker composition wiring + per-truth metrics. | 2 days |

### ssatc-fuse (C)

| M | Scope | Effort |
|---|---|---|
| C1 | JSONL I/O. ~200 LoC of bounded C string handling. IKOS clean from day one. | 3-4 days |
| C2 | Fixed-size matrix math (6×6, 3×3, 2×2). ~300 LoC. | 3-4 days |
| C3 | EKF predict + update. ~400 LoC. | 1 week |
| C4 | Mahalanobis gating + GNN auction. ~300 LoC. | 1 week |
| C5 | Track lifecycle state machine. ~200 LoC. | 3-4 days |
| C6 | Build system, IKOS configuration, gcov target, regression suite. | 3-4 days |
| C7 | DO-278A overlay (optional): plans, standards, HLR, LLR, traceability matrix, methodology writeup. | 4-6 weeks |

### Cross-cutting

- **Coordinate-frame correctness.** Tests at every boundary
  (degrees↔radians, ENU↔WGS84, MSL↔WGS84 height). Easy bug class.
- **Deterministic replay.** Both Python and C sides replay a recorded
  detection stream byte-identically across runs (modulo timestamp).
  Enables regression.
- **Display layer.** Deferred. Currently undecided between feeding a
  CRC fork (FSD-formatted track stream) and a custom web scope showing
  pre-fusion physics. Both are downstream consumers of the same JSONL
  the pipeline already produces; the architecture doesn't change.

## References

Organized by what each source is *good for*. Where multiple URLs serve
similar purposes, the canonical one is kept.

### Authoritative — FAA primary

- **FAA Radar Divestiture Program — Terminology**
  https://www.faa.gov/air_traffic/technology/radar_divestiture/terminology
  Glossary distinguishing cooperative (secondary) vs non-cooperative
  (primary) radar, ASR-8/9/11, ATCBI-5/6, Mode S, ARSR-4, CARSR, etc.
  Canonical FAA vocabulary used throughout this project.

- **FAA AIM Chapter 4 §5 — Surveillance Systems**
  https://www.faa.gov/air_traffic/publications/atpubs/aim_html/chap4_section_5.html
  ASR vs ARSR definitions, ATCBI / Mode S overview, PAR.

- **FAA ASR-11 / Digital Airport Surveillance Radar**
  https://www.faa.gov/air_traffic/technology/asr-11

- **FAA En Route Automation Modernization (ERAM)**
  https://www.faa.gov/air_traffic/technology/eram

- **FAA Order JO 6100.1H — ERAM maintenance**
  https://www.faa.gov/documentLibrary/media/Order/6100.1H2.pdf
  ERAM maintenance and certification requirements. Useful context
  for the DO-278A discussion.

- **Oakland Air Route Traffic Control Center (ZOA)**
  https://www.faa.gov/about/office_org/headquarters_offices/ato/service_units/air_traffic_services/artcc/oakland
  The center this simulator targets.

- **FAA Order JO 7110.65 — Air Traffic Control**
  https://www.faa.gov/air_traffic/publications/atpubs/atc_html/
  Chapter 5-5 = radar separation; Chapter 13 = decision support tools.

- **FAA Pilot/Controller Glossary**
  https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/

- **FAA HF tech note — En Route Controller Commands: Frequency of Use (2006)**
  https://hf.tc.faa.gov/publications/2006-en-route-air-traffic-controller-commands/full_text.pdf

- **FAA HF tech note — Methods for Examining Possible Effects of ERAM (2006)**
  https://hf.tc.faa.gov/publications/2006-methods-for-examining-possible-effects/full_text.pdf

### Real-world ATC client documentation (VATSIM)

- **CRC — Cockpit Radar Client public documentation**
  https://crc.virtualnas.net/docs/

- **CRC ERAM command reference**
  https://docs.virtualnas.net/crc/eram/
  Includes STCA logic (5 sec cycle, 4 min lookahead, 5 nm / 3 nm
  laterally, 1000 ft vertically, intent-aware).

- **CRC STARS command reference**
  https://docs.virtualnas.net/crc/stars/

- **vEDST — virtual EDST documentation**
  https://docs.edst.vfds.dev/
  Open-source recreation of the EDST D-side strategic display.

- **vice — open-source ATC simulator**
  https://github.com/mmp/vice
  Go-language ATC sim with STARS + ERAM implementations. GPL v3.

- **vice project page**
  https://pharr.org/vice/

### Radar equipment

- **ARSR-4 (Wikipedia)**
  https://en.wikipedia.org/wiki/Air_Route_Surveillance_Radar

- **ASR-9 (Wikipedia)**
  https://en.wikipedia.org/wiki/ASR-9

- **ASR-11 (Wikipedia)**
  https://en.wikipedia.org/wiki/ASR-11

- **Joint Surveillance System (Wikipedia)**
  https://en.wikipedia.org/wiki/Joint_Surveillance_System
  Mt Tam is J-33; Rainbow Ridge is J-83A; Paso Robles is J-32.

- **Mode S / Secondary Surveillance Radar (Wikipedia)**
  https://en.wikipedia.org/wiki/Secondary_surveillance_radar

- **GEF J-33 (Mt Tamalpais site, Wikipedia)**
  https://en.wikipedia.org/wiki/Ground_Equipment_Facility_J-33

- **Rainbow Ridge FAA Radar Site (FortWiki)**
  https://fortwiki.com/Rainbow_Ridge_FAA_Radar_Site

- **Paso Robles FAA Radar Site (FortWiki)**
  https://fortwiki.com/Paso_Robles_FAA_Radar_Site

- **Battle Mountain FAA Radar Site (FortWiki)**
  https://fortwiki.com/Battle_Mountain_FAA_Radar_Site

- **Radomes.org**
  https://www.radomes.org/museum/
  Comprehensive index of US radar sites with coordinates, equipment
  history, photos.

- **FortWiki: California Radar Sites**
  https://fortwiki.com/Category:California_Radar_Sites

### ADS-B data sources

- **adsb.lol**
  https://api.adsb.lol/docs
  Volunteer-run aggregator. API is wire-compatible with ADSBExchange
  Rapid API v2. Currently no API key required. Source at
  https://github.com/adsblol/api. The Stone Soup fork ships
  `stonesoup/reader/adsblol.py` providing `AdsbLolDetectionReader`
  and `AdsbLolGroundTruthReader`.

- **OpenSky Network**
  https://opensky-network.org/
  Free academic-friendly ADS-B aggregator. Rate-limited; some
  endpoints now require auth.

- **ADS-B Exchange**
  https://www.adsbexchange.com/

- **dump1090 (FlightAware fork)**
  https://github.com/flightaware/dump1090
  Reference open-source 1090ES decoder for RTL-SDR dongles.

### Tracking, fusion, and estimation

- **Stone Soup (Dstl)**
  https://github.com/dstl/Stone-Soup
  The Python tracking framework. MIT-licensed, UK Dstl.

- **Stone Soup tutorials**
  https://stonesoup.readthedocs.io/en/latest/auto_tutorials/index.html

- **Stone Soup OpenSky demo**
  https://github.com/dstl/Stone-Soup/blob/main/docs/demos/OpenSky_Demo.py
  Live ADS-B → simulated radar → tracker → folium map. The pattern
  our adsb.lol setup mirrors.

- **Bar-Shalom, Li, Kirubarajan — *Estimation with Applications to
  Tracking and Navigation* (2001).** The textbook. Kalman variants,
  association, IMM, performance bounds.

- **Blackman & Popoli — *Design and Analysis of Modern Tracking
  Systems* (1999).** More applied, ATC-flavored.

- **MIT-LL Kuchar — A Review of Conflict Detection and Resolution
  Modeling Methods.**
  http://www.mit.edu/~jkkuchar/ATC-102.pdf

- **MITRE CAASD URET paper.**
  https://www.mitre.org/sites/default/files/pdf/celio_user_request.pdf
  The conflict-probe algorithm that became EDST.

- **EUROCONTROL ARTAS**
  https://www.eurocontrol.int/product/artas
  The European en-route tracker spec.

### Simulation infrastructure

- **BlueSky (TU Delft)**
  https://github.com/TUDelft-CNS-ATM/bluesky
  Open ATC simulator with BADA-compatible performance. GPL v3.

- **BADA — Base of Aircraft Data (EUROCONTROL)**
  https://www.eurocontrol.int/model/bada
  Aircraft performance database. Free non-commercial license.

- **OpenAP (TU Delft)**
  https://github.com/junzis/openap
  Open-source aircraft performance models, no licensing process.

### Standards

- **RTCA DO-278A** — Software Integrity Assurance for CNS/ATM
  Systems. The ground-based ATC software standard. AL1-AL6.
- **RTCA DO-178C** — Software Considerations in Airborne Systems.
- **RTCA DO-330** — Tool Qualification.
- **MISRA C:2012** — C coding standard.
- **NIMA TR8350.2** — WGS84 geodetic system definition.
- **ICAO 7488/3** — ISA standard atmosphere.
- **ICAO Doc 4444** — PANS-ATM.
- **Vincenty (1975)** — Direct and Inverse Solutions of Geodesics
  on the Ellipsoid.

### DEM / terrain

- **USGS 3DEP / SRTM**
  https://www.usgs.gov/3d-elevation-program
  Free 1-arc-second (~30 m) DEM coverage of the US.

- **NASA SRTM v3**
  https://lpdaac.usgs.gov/products/srtmgl1v003/
  Global 1-arc-second DEM.

### Things deliberately *not* linked

- Decompiled CRC source. EULA violation; would taint any clean-room
  work derived from it.
- Classified radar specifications. Numbers used here are
  public-domain estimates, not controlled material.

## License

Project code is MIT. Radar parameters and site information come from
public-domain sources; the textual descriptions in this README are
original commentary.

The Stone Soup framework is MIT-licensed by UK Dstl. No third-party
ADS-B data is bundled.
# SensorFusionSystem
