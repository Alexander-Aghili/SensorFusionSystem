# ssatc phase plan

The full roadmap for the project. Status is tracked per phase; see
`design-notes.md` for how the completed phases are implemented and
`wire-format.md` for the normative ASTERIX profile.

| Phase | Scope | Status |
|-------|-------|--------|
| A | ASTERIX Cat 048 / 062 spec lock-down | **Done** (2026-07-04) |
| B | Stone Soup fork: Cat 048 emitter | **Done** (2026-07-04) |
| C | Stone Soup fork: PSR/SSR sensor + physics | **Done** (2026-07-04) |
| D | Stone Soup fork: project-specific subpackage | **Done** (2026-07-04) |
| E | C fusion engine: ASTERIX I/O | Interface header written (`ssatc-fuse/include/ssatc/asterix.h`); implementation pending |
| F | C fusion engine: tracker algorithms | Not started |
| G | C fusion engine: verification | Not started |
| H | Display shim | Not started |
| I | DO-278A overlay (optional) | Not started |

## Phase A — ASTERIX Cat 048 / 062 spec lock-down

- **A1.** `docs/wire-format.md` listing exactly which data items per
  category we populate, with EUROCONTROL spec section references. Just
  Cat 048 (radar plots, Stone Soup's output) and Cat 062 (system
  tracks, the C engine's output).
- **A2.** Validate by hand-encoding 10–20 reference records per
  category and round-tripping through CroatiaControl's open-source
  asterix-toolkit decoder.
- **A3.** Save the records as binary fixtures in
  `tests/asterix_fixtures/`. Both Stone Soup and the C engine use them
  as conformance tests.

*Delivered:* 17 Cat 048 + 12 Cat 062 fixtures, `manifest.json` with
build parameters and expected decoded values,
`tests/generate_fixtures.py` (independent hand-encoder),
`tests/test_fixtures_decode.py`.

## Phase B — Stone Soup fork: Cat 048 emitter

- **B1.** Encoder primitives in
  `stonesoup/writer/asterix/primitives.py`: FSPEC bitmap builder,
  octal-packed Mode 3/A, 16-bit polar (range LSB 1/256 NM, azimuth LSB
  360/2^16 deg), 24-bit Mode S address, 1/128-sec time-of-day, IA5.
- **B2.** Cat 048 writer in `stonesoup/writer/asterix/cat048.py`.
  Encodes a Stone Soup Detection from PsrSsrSensor into one Cat 048
  record. Round-tripped against Phase A fixtures.
- **B3.** UDP multicast sink in
  `stonesoup/writer/asterix/multicast.py`. Wraps the writer. One
  multicast group per sensor. Localhost-only by default; configurable
  per scenario.
- **B4.** PCAP recorder side-channel records Cat 048 multicast for
  replay (development convenience, lets you re-run the C engine
  without re-pulling adsb.lol traffic).

*Delivered:* all of the above plus byte-identical conformance tests
against the Phase A fixtures (`tests/test_cat048_writer.py`,
`tests/test_multicast_pcap.py`).

## Phase C — Stone Soup fork: PSR/SSR sensor + physics

- **C1.** Dual-modality PsrSsrSensor in
  `stonesoup/sensor/radar/psr_ssr.py`. One site, two parallel streams.
  Shared position/antenna height; independent per-modality parameters.
- **C2.** Horizon physics in
  `stonesoup/sensor/radar/physics/horizon.py`. 4/3-Earth default;
  optional DEM-backed terrain shadowing via a strategy that consumes a
  raster passed by the caller. Configurable k-factor.
- **C3.** Detection-probability physics in `physics/pd_models.py`.
  ConstantPd, InverseFourthPowerPd (PSR), InverseSquarePd with cliff
  (SSR), RCS-aware variants.
- **C4.** Clutter physics in `physics/clutter.py`. Abstract interface
  plus uniform-Poisson and bearing-sector-intensity implementations.
- **C5.** MDV physics in `physics/mdv.py`. PSR-only
  tangential-velocity dropout.

*Delivered:* all of the above plus `physics/geodesy.py` (WGS-84
ECEF/ENU, polar, destination point) and tests
(`tests/test_geodesy.py`, `tests/test_physics.py`,
`tests/test_psr_ssr_sensor.py`), including seeded byte-determinism.

## Phase D — Stone Soup fork: project-specific subpackage

- **D1.** Create `stonesoup/ssatc/` with `scenarios/`, `loader.py`,
  `runner.py`, `__main__.py`.
- **D2.** Port the 12-site config to
  `stonesoup/ssatc/scenarios/bay_area_radars.json`. Keep site-type
  templates and per-site overrides.
- **D3.** Top-level scenario YAML at
  `stonesoup/ssatc/scenarios/bay_area.yaml`. References the JSON,
  adsb.lol truth source, physics choices, output multicast endpoints +
  PCAP path.
- **D4.** Scenario loader instantiates PsrSsrSensor objects with
  physics strategies wired up.
- **D5.** Bay Area DEM cache `bay_area_terrain.npz` (SRTM-class
  terrain over ZOA / NorCal; sourced from AWS Open Data elevation
  tiles via `python -m stonesoup.ssatc build-terrain`).
- **D6.** Hand-authored clutter maps `bay_area_clutter.json` (per-site
  bearing-sector intensity).
- **D7.** Aircraft-type → RCS table (`data/rcs_table.json`).
- **D8.** Scenario runner orchestrates adsb.lol JSON → sensors →
  Cat 048 multicast (+ optional PCAP). CLI:
  `python -m stonesoup.ssatc run --scenario bay_area`.

*Delivered:* all of the above plus loader/runner tests with a stub
reader (`tests/test_ssatc_scenario.py`).

## Phase E — C fusion engine: ASTERIX I/O

- **E1.** Build system: Makefile with
  `-Wall -Wextra -Wpedantic -std=c17 -fsanitize=undefined` for dev.
  Separate dev, verify, release targets. IKOS + gcov hooks in verify.
  No external dependencies.
- **E2.** Cat 048 decoder in `src/asterix/cat048.c`. Bounded-memory
  parsing. Round-tripped against Phase A fixtures and against records
  produced by the Stone Soup writer.
- **E3.** UDP multicast input in `src/io/multicast_in.c`.
  Single-threaded select/poll. No dynamic allocation after init.
- **E4.** Cat 062 encoder in `src/asterix/cat062.c`. Round-tripped
  against Phase A fixtures.
- **E5.** UDP multicast output in `src/io/multicast_out.c`.
- **E6.** PCAP replay mode. Alternative input from a .pcap for
  deterministic regression.

*Started:* interface header `ssatc-fuse/include/ssatc/asterix.h`
(integer wire counts at the boundary, cursor decode API, fixed-buffer
encode API, `rint`-based round-half-even quantization).

## Phase F — C fusion engine: tracker algorithms

- **F1.** Fixed-size matrix primitives (6×6, 6×3, 3×6, 3×3).
  Hand-coded. No LAPACK. ~300 LoC.
- **F2.** Extended Kalman Filter in `src/tracker/ekf.c`. State
  `[x, vx, y, vy, z, vz]`. Bounded loops, no dynamic allocation,
  deterministic. ~400 LoC.
- **F3.** Mahalanobis gating in `src/tracker/gate.c`. Chi-square
  threshold at 99% for the measurement dimensionality.
- **F4.** GNN data association in `src/tracker/associator.c`.
  Hungarian / auction, iterative, bounded by `#define MAX_TRACKS` and
  `#define MAX_DETECTIONS_PER_CYCLE`. ~300 LoC.
- **F5.** Track lifecycle in `src/tracker/lifecycle.c`. Initiate
  (3-of-5), confirm, coast, delete (covariance-trace threshold).
  ~200 LoC.
- **F6.** Optional Mode 3/A correlation in association. Bias /
  hard-gate when both detections carry a code.

## Phase G — C fusion engine: verification

- **G1.** Unit tests per algorithm module against hand-built inputs
  and expected outputs.
- **G2.** Conformance tests using Phase A fixtures: every fixture
  decodes correctly, every emitted record encodes correctly.
- **G3.** Regression suite. N scenarios as PCAP files with expected
  Cat 062 outputs. CI runs the suite each commit; outputs must be
  byte-identical across runs.
- **G4.** IKOS analysis target zero unresolved warnings. False
  positives get written-justification suppressions.
- **G5.** gcov coverage target >95% statement and decision.
- **G6.** Deterministic-replay test: same PCAP in, ten times,
  byte-identical Cat 062 out.
- **G7.** Tool qualification documentation describing how IKOS and
  gcov would be qualified at TQL-5 for a real certification effort.

## Phase H — Display shim

- **H1.** Document the Cat 062 → CRC FSD mapping: track ID → callsign,
  Cat 062 position/velocity → FSD `@N` packet fields, Mode 3/A →
  transponder code, etc.
- **H2.** Build the shim. Standalone program (Python is fine, no IKOS
  overhead). Subscribes to the C engine's Cat 062 multicast group,
  emits FSD packets to a configured destination. ~300–500 LoC.
- **H3.** Live demo: adsb.lol JSON → Stone Soup → Cat 048 multicast →
  C fusion engine → Cat 062 multicast → shim → CRC scope. The money
  shot for the project writeup.

## Phase I — DO-278A overlay (optional, on the C engine only)

- **I1.** Plans: PSAC, SDP, SVP, SCMP, SQAP at AL4 scope.
- **I2.** Standards documents: project requirements standard, design
  standard, code standard.
- **I3.** ~50 HLR describing surveillance fusion behavior at the
  system level.
- **I4.** ~200 LLR describing implementation. Bidirectional
  traceability.
- **I5.** Requirements-based tests, one per LLR minimum.
- **I6.** Verification records: checklist-based reviews, IKOS output +
  interpretation, coverage analysis.
- **I7.** `METHODOLOGY.md` mapping each AL4 objective to specific
  evidence.

## Cross-cutting

- **Coordinate frames.** Tests at every boundary (degrees↔radians,
  ENU↔WGS84, MSL↔WGS84 height, ASTERIX time-of-day↔Unix-epoch).
- **SAC/SIC registry** documented in the scenario YAML and
  `wire-format.md`. Per-sensor system-area-code /
  system-identification-code assignments (SAC 25; SIC 1–99 radar
  sites, SIC 100 the SDPS).
- **Determinism.** All RNG seeded from scenario config. Same scenario
  + same seed = byte-identical Cat 048 stream.
- **Performance budget.** Terrain ray-casting per detection and
  multicast latency are the obvious hotspots. Real-time target:
  pipeline runs ≥2× faster than wall clock. (Terrain cost is moved to
  scenario-load time by precomputed per-azimuth masks; a live 12-site
  scan currently completes in <5 s wall clock.)
