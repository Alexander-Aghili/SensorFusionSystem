# ssatc (Surveillance Simulation for ATC) design notes

Companion to `wire-format.md` (the normative ASTERIX contract) and
`phase-plan.md` (the full A–I roadmap with per-phase status). This
document explains how the code implements the completed phases, why it
is shaped the way it is, and where the sharp edges are. File paths are
relative to the repository root.

## The shape of the whole thing

```
                adsb.lol HTTP API  (real aircraft, ~1 Hz truth)
                      │
                      ▼
    stonesoup/reader/adsblol.py             ground-truth reader
                      │  GroundTruthPath (lon/lat/alt + metadata)
                      ▼
    stonesoup/sensor/radar/psr_ssr.py       Phase C — sensor
      uses stonesoup/sensor/radar/physics/  Phase C — strategies
                      │  Detection (azimuth_rad, range_m + metadata)
                      ▼
    stonesoup/writer/asterix/               Phase B — codec + transport
                      │  ASTERIX Cat 048 data blocks
                      ▼
    UDP multicast 239.192.48.<SIC>:15048    (+ optional .pcap recording)
                      │
                      ▼
    examples/scope.py                       demo PPI display
    ssatc-fuse/                             C engine (Phases E+), consumes
                                            the same stream

    docs/wire-format.md + tests/asterix_fixtures/    Phase A — the contract
    that pins every encoder and decoder on both sides of the C boundary
```

The design bet throughout: pure codec functions and physics strategies
at the bottom, Stone Soup classes only as a thin shell at the top.
Everything below `multicast.py` and `psr_ssr.py` is plain Python that
tests and runs without Stone Soup.

## Phase A — the wire-format contract

### Why the fixture generator is deliberately independent

The trap in round-trip testing is circularity: if the same code encodes
a fixture and decodes it in the test, a shared misreading of the spec
passes silently. Three independent implementations are therefore kept
in play:

1. `tests/generate_fixtures.py` — hand-encodes records with raw
   `struct.pack` and bit arithmetic; it never imports the Phase B
   library.
2. CroatiaControl `asterix_decoder` (PyPI) — a third-party decoder
   driven by its own XML item definitions.
3. `stonesoup/writer/asterix/` — the production encoder.

The conformance chain in `tests/`:

- `test_fixtures_decode.py`: hand-encoded bytes → third-party decoder →
  expected values (our reading of the spec matches theirs).
- `test_cat048_writer.py`: production encoder → byte-identical to the
  fixtures (the library implements the same profile, not merely a
  decodable one).
- The C engine inherits obligations 3 and 4 of `wire-format.md`
  (decode every Cat 048 fixture; byte-identically encode every Cat 062
  fixture).

`manifest.json` carries both sides per fixture: `build`
(engineering-unit constructor kwargs, field-for-field identical to
`Cat048Report`, so the writer test is `Cat048Report(sac=25, **build)`)
and `decoded` (what the third-party decoder must report).

### ASTERIX structure in one minute

A data block is `CAT (1) | LEN (2, big-endian, includes the 3-octet
header) | records…`. Each record starts with an FSPEC bitmap declaring
which data items follow: bit 8 of the first octet is Field Reference
Number (FRN) 1 … bit 2 is FRN 7; bit 1 (FX) means another FSPEC octet
follows. The FRN→item mapping (the UAP) is fixed per category by the
spec, and items appear in FRN order.

The FSPEC builder in `primitives.py`:

```python
def fspec(frns):
    frns = set(frns)
    n_octets = (max(frns) + FRNS_PER_FSPEC_OCTET - 1) // FRNS_PER_FSPEC_OCTET
    octets = bytearray(n_octets)
    for frn in frns:
        octet_index, position = divmod(frn - 1, FRNS_PER_FSPEC_OCTET)
        octets[octet_index] |= 1 << (FRNS_PER_FSPEC_OCTET - position)
    for i in range(n_octets - 1):
        octets[i] |= 1 << FSPEC_FX_BIT
    return bytes(octets)
```

FRN 1 → bit 0x80, FRN 7 → bit 0x02, FX set on all but the last octet.
A PSR-only plot (FRNs 1–4) has the one-octet FSPEC `0xF0`, visible by
eye in fixture hexdumps.

### Field encodings worth knowing

| Field | Encoding | Gotcha |
|---|---|---|
| Time of day (I048/140, I062/070) | u24, LSB 1/128 s since UTC midnight | wraps at midnight; max legal 86399.9921875 s |
| Polar position (I048/040) | RHO u16 LSB 1/256 NM; THETA u16 LSB 360/2^16 ° | RHO saturates at 255.996 NM — why ARSR Cat 048 stops at 250 NM |
| Mode 3/A (I048/070, I062/060) | 12 bits = 4 octal digits (`int(code, 8)`); V/G/L (or CH) at bits 16/15/14 | V = 0 means *validated* (inverted sense) |
| Flight level (I048/090) | 14-bit two's complement, LSB 1/4 FL (25 ft) | negative FLs are legal below-MSL pressure altitudes |
| Mode S address (I048/220) | raw 24 bits | |
| Callsign (I048/240, I062/245) | 8 chars × 6 bits = 6 octets, ICAO Annex 10 vol. IV table 3-9 subset | a 48-bit big-endian bit string, not byte-per-char: `packed = (packed << 6) \| code` |
| WGS-84 position (I062/105) | s32 lat/lon, LSB 180/2^25 ° (≈ 60 cm) | |
| Cartesian track state (I062/100, /185) | s24 X/Y LSB 0.5 m; s16 Vx/Vy LSB 0.25 m/s | velocity rails at ±8191.75 m/s, pinned by `cat062_max_velocity` |

Conventions both sides must share (normative in `wire-format.md`):
round-half-even quantization, azimuth reduced mod 360° before
quantization, minimal FSPEC, variable items emitted as first part only.

### Decoder quirks found by round-tripping

The CroatiaControl decoder names I062/070's field `ToT` (not `ToD`) and
reports I062/135 and /136 in feet (350 FL → 35000.0) while reporting
Cat 048 I048/090 in FL units. Checking the manifest against a foreign
decoder is the only reason these are known.

## Phase B — the Cat 048 writer stack

### Layering

```
primitives.py    field-level codecs, no dependencies
cat048.py        Cat048Report dataclass + UAP table (pure codec)
                 + report_from_detection (the only Stone-Soup-aware seam)
multicast.py     UdpMulticastSender + Cat048MulticastWriter (transport)
pcap.py          PcapRecorder (transport side-channel)
```

### The declarative UAP table

The record encoder is a table of `(FRN, encode)` pairs; an encoder
returns `None` when its item is absent:

```python
def encode_report(report):
    items = [(frn, encode(report)) for frn, encode in _UAP]
    present = [(frn, item) for frn, item in items if item is not None]
    return (primitives.fspec(frn for frn, _ in present)
            + b"".join(item for _, item in present))
```

Presence decisions, FSPEC bits and byte order fall out of one list and
cannot disagree. Adding I048/130 later is one row plus one primitive.

### Multicast on localhost

`UdpMulticastSender` defaults express "localhost-only by default" as
socket options: `IP_MULTICAST_TTL = 0` (datagrams never leave the
host), `IP_MULTICAST_LOOP = 1` (the kernel loops a copy to local group
members — the only delivery path at TTL 0), `IP_MULTICAST_IF =
127.0.0.1`. Raising the TTL and pointing at a real interface in the
scenario config is all that multi-host operation needs.

### PCAP synthesis

`pcap.py` fabricates the frame around each datagram rather than
capturing it (no root, no interface): classic pcap global header
(magic 0xA1B2C3D4, version 2.4, linktype 1), destination MAC per
RFC 1112 §6.4 (`01:00:5e` + low 23 bits of the group address), IPv4
header with a real ones'-complement checksum, UDP checksum 0
(legal per RFC 768). `test_udp_frame_ip_checksum_is_valid` asserts the
property routers verify: the full header sums (with carry folding) to
0xFFFF. Timestamps come from scenario time, so recordings are
deterministic and replayable; `tcpdump -r` is the acceptance test.

### The adapter seam

`report_from_detection(detection, sac, sic)` is the single place Stone
Soup conventions meet ASTERIX conventions: state vector
`[azimuth_rad, range_m]` → degrees/NM, timestamp → seconds since
midnight, metadata keys (`squawk`, `icao24`, `callsign`,
`flight_level`, `report_type`) → items.

### Named constants

Every protocol or physics number carries a name
(`THETA_LSB_DEG = FULL_CIRCLE_DEG / AZIMUTH_COUNTS`, `IA5_CHAR_BITS`,
`_IPV4_CHECKSUM_OFFSET`, …). Where the same scale appears in both the
encode and the expected-decode paths of the fixture generator, one
constant feeds both, so they cannot drift. The refactor was proved
byte-neutral by hashing all fixtures before and after regeneration.

## Phase C — sensor and physics

### Geodesy (`physics/geodesy.py`)

Geodetic → ECEF on the WGS-84 ellipsoid
(`a = 6378137`, `f = 1/298.257223563`, `e² = f(2−f)`):

```
N(φ) = a / √(1 − e²·sin²φ)
x = (N+h)·cosφ·cosλ,  y = (N+h)·cosφ·sinλ,  z = (N(1−e²)+h)·sinφ
```

ECEF → ENU by subtracting the site vector and rotating through the
East/North/Up basis. Polar is then `az = atan2(east, north) mod 2π` —
atan2(E, N), not the math-convention atan2(y, x), because compass
azimuth runs clockwise from north. This one line is where most bearing
bugs are born; `test_enu_to_polar_cardinal_directions` pins east → 90°,
south → 180°, up → elevation 90°.

### Horizon (`physics/horizon.py`)

**4/3-Earth.** The standard atmosphere refracts radar rays downward;
scaling the Earth radius by k = 4/3 lets rays be drawn straight
(Skolnik ch. 12). Mutual visibility:

```
d_horizon = √(2·k·R·h_antenna) + √(2·k·R·h_target)
```

A 30 m antenna sees a surface target to ~23 km but a 10 000 m target to
~435 km — why en-route radars track airliners at 250 NM and see nothing
low.

**Terrain shadowing.** The site never moves, so
`TerrainShadowHorizon` ray-marches the DEM once per azimuth sector at
construction, recording the running maximum of the terrain's *apparent
elevation* over the curved effective Earth:

```python
def _apparent_elevation_rad(self, height_m, ground_range_m):
    drop_m = ground_range_m**2 / (2 * self.effective_radius_m)
    return np.arctan2(height_m - self.antenna_height_m - drop_m,
                      ground_range_m)
```

The `d²/2R_eff` term is the Earth falling away under the ray. At
runtime `visible()` computes the target's apparent elevation with the
same formula and compares against `mask[sector]` — one subtract, one
atan2, one lookup. Two properties fall out: over flat terrain the mask
converges to the smooth-earth grazing angle ≈ −√(2h/R_eff), so the
terrain model subsumes the 4/3-Earth check; and the O(sectors×samples)
cost lands at scenario-load time, which is how the ≥2× real-time budget
survives 12 sites. `ElevationGrid.from_npz` will load the Phase D
`bay_area_terrain.npz` raster.

### Detection probability (`physics/pd_models.py`)

- **PSR — `InverseFourthPowerPd`.** The radar equation gives
  SNR ∝ σ/R⁴. Anchored at (R₀, Pd₀, σ₀):

  ```
  Pd(R, σ) = Pd₀ ^ ( 1 / [ (R₀/R)⁴ · (σ/σ₀) ] )
  ```

  Exact at the anchor, monotonic in R and RCS, → 1 close in, → 0 far
  out. At 2R₀ it is Pd₀¹⁶ (0.9 → 0.185, pinned by test). The exponent
  form matches the Swerling-1 shape Pd ≈ Pfa^(1/(1+SNR)); a full
  Marcum-Q curve later changes only this class.

- **SSR — `InverseSquarePd`.** Beacon radar is a two-way link with
  large margin: the reply is near-certain until the budget runs out,
  then dies fast. Model: plateau × logistic cliff,
  `Pd = plateau / (1 + exp((R − R_max)/w))`, w = 2 NM.

- RCS-awareness is plumbing, not subclassing: the sensor resolves
  `rcs_table[aircraft_type]` (Phase D7 table) and passes it into
  `probability()`.

### Clutter and MDV

`UniformPoissonClutter` and `BearingSectorClutter` (per-sector Poisson
intensities, the shape Phase D6's hand-authored maps need); wraparound
sectors (350°→10°) are tested. MDV: an MTI filter cancels small radial
velocities. Radial speed from the ADS-B vector is
`v_r = gs · cos(track − azimuth)`; `HardMdv` multiplies PSR Pd by 0 (or
a residual) below threshold. Emergent, tested behavior: a tangential
target loses PSR but keeps SSR — its report degrades TYP 7 → TYP 5,
exactly what a real scope shows.

### The sensor (`psr_ssr.py`)

Per-truth flow inside `measure()`:

```
geometry (once, shared) ─► cone-of-silence gate ─► horizon gate
   ─► PSR channel: range gate → Pd(geometry, rcs) × MDV factor → draw
   ─► SSR channel: transponder present? → range gate → Pd → draw
   ─► merge: report type from (psr_hit, ssr_hit, valid Mode S address)
   ─► measurement noise from the winning channel's sigmas (SSR wins)
   ─► scan-time stamp: t + rotation_period · (azimuth / 2π)
+ clutter plots appended as stonesoup Clutter objects
```

Domain gates as logic: no transponder → SSR cannot see the target
(PSR-only TYP 1); Mode C altitude quantized to 100 ft vs 25 ft for
Mode S; callsigns sanitized to the IA5 subset before they can reach the
encoder.

**Determinism** (needed for "same scenario + seed → byte-identical
Cat 048", a Phase G prerequisite) required two deliberate moves:

1. Each sensor owns `np.random.default_rng(seed)` and `measure()`
   iterates `sorted(ground_truths, key=self._truth_key)` — Python set
   order varies per run and would otherwise permute RNG draws.
2. `Cat048MulticastWriter.write()` sorts reports by
   `(time_of_day, azimuth, range)` before encoding, because the
   detection set is unordered too.

`test_same_seed_produces_identical_cat048_bytes` runs the full
8-aircraft + clutter pipeline twice per seed and compares bytes.

### The bug only live data could find

adsb.lol's `hex` field can be tilde-prefixed (`~2b18cc`) — the
readsb/tar1090 convention for non-ICAO synthetic addresses (TIS-B,
MLAT). Not a valid 24-bit Mode S address, and such targets must not be
typed Mode S. `valid_mode_s_address()` in `cat048.py` gates report
typing in the sensor and address emission in the adapter; squawks are
validated against `^[0-7]{4}$`. Regression tests pin both.

## C interface header (`ssatc-fuse/include/ssatc/asterix.h`)

The first artifact of the C engine: the boundary types and API,
written before any `.c`, mirroring `wire-format.md`.

Design decisions:

- **Integer counts at the boundary, not doubles.** Structs store raw
  wire counts (`rho_256nm`, `tod_128s`, `latitude_wgs84`, …) with
  `static inline` converters in both directions. Byte-exact round-trip
  (the Phase G regression requirement) is only provable when the
  boundary types are exact; doubles live inside the tracker only.
- **Cursor decode, fixed-buffer encode.** `ssatc_cat048_reader` +
  `ssatc_cat048_next()` iterate records out of a caller-supplied buffer
  with no allocation; `ssatc_cat062_encode()` appends into a
  caller-supplied buffer with explicit capacity. Every object is
  stack-placeable and every loop bounded
  (`SSATC_MAX_REPORTS_PER_BLOCK`) — the shape IKOS can verify.
- **`rint()` for quantization.** Under the default FE_TONEAREST
  rounding mode `rint` is round-half-even, matching the wire-format
  convention and Python `round`.
- Status codes are a single `ssatc_status` enum (negative = error,
  `SSATC_DONE` = iterator exhausted); presence of optional items is a
  `has_*` flag per item, mirroring the `None` fields of
  `Cat048Report`.

Verified: compiles clean under
`gcc -std=c17 -Wall -Wextra -Wpedantic -Wconversion -fsanitize=undefined`
and the converters reproduce fixture `cat048_modes_rollcall` exactly
(tod 27354.6015625 s, rho 197.68359375 NM, theta 340.13671875°,
FL 330).

## Phase D — the scenario subpackage (`stonesoup/ssatc/`)

Everything scenario-specific lives in one place, data-driven:

```
stonesoup/ssatc/
  scenarios/bay_area.yaml          top-level scenario (truth source, physics,
                                   output endpoints, seed)
  scenarios/bay_area_radars.json   12 sites = 2 templates (asr9, arsr4)
                                   deep-merged with per-site overrides
  scenarios/bay_area_clutter.json  hand-authored bearing-sector intensities,
                                   keyed by SIC
  data/rcs_table.json              ICAO type designator -> RCS m^2
  data/bay_area_terrain.npz        DEM cache (built, not committed by hand)
  loader.py                        YAML/JSON -> PsrSsrSensor + Station list
  runner.py                        reader -> sensors -> writers loop, stats
  terrain.py                       DEM builder from AWS elevation tiles
  __main__.py                      python -m stonesoup.ssatc {run,build-terrain,list}
```

Design choices:

- **Templates + overrides, deep-merged.** A site is
  `_deep_merge(templates[site.type], site)`, so "Fresno has a 55 NM
  PSR" is a two-line override, not a copy of the whole template.
- **Seeds are derived, not listed**:
  `site_seed = scenario_seed * SITE_SEED_STRIDE + sic`. One number in
  the YAML controls the entire deterministic run;
  `test_runner_is_deterministic` re-loads the scenario and reruns,
  asserting identical per-site byte counts.
- **The SAC/SIC registry doubles as the addressing plan**: group
  `239.192.48.<SIC>`, so a receiver needs no lookup table.
- **Terrain is a cache with graceful fallback.** `terrain.py` fetches
  Mapzen/AWS Open Data `elevation-tiles-prod` terrarium tiles
  (decode: `R·256 + G + B/256 − 32768`, bathymetry clamped to sea
  level), reprojects Web-Mercator rows to a non-uniform latitude grid
  (which `ElevationGrid`'s searchsorted bilinear handles natively),
  and writes a compressed npz. If the npz is absent, the loader falls
  back to `EffectiveEarthHorizon` per site rather than failing. Each
  site's shadow mask is only marched to that site's own maximum range,
  which keeps 12-site load under a second.
- The runner takes an injectable `reader`, so tests drive it with a
  stub instead of the network.

Measured: one live scan of all 12 sites against ~380 real aircraft
(1200+ plots) completes in under 5 s wall clock including scenario
load and the adsb.lol fetch — inside the 5 s truth cadence.

## C interface header addendum

See `ssatc-fuse/include/ssatc/asterix.h` and the section above.

## Live demo

`examples/bay_area_live.py`: two representative sites — an Oakland ASR
(SIC 1: 4.7 s scan, 60 NM PSR / 100 NM SSR, MDV, light clutter) and the
Mill Valley ARSR on Mt Tamalpais (SIC 2: 12 s scan, 250/250 NM, 784 m
antenna). Group = `239.192.48.<SIC>`: the SAC/SIC registry doubles as
the addressing plan. `examples/scope.py`: joins the groups, decodes
with `asterix`, draws a dark PPI (`set_theta_zero_location("N")`,
`set_theta_direction(-1)` for north-up/clockwise), 60 s fading trails,
per-site colors, callsign labels.

```bash
venv/bin/python examples/scope.py            # terminal 1
venv/bin/python examples/bay_area_live.py    # terminal 2
```

Useful flags: `--pcap-dir out/` records each stream for replay into the
C engine; `--scans N` limits the run; `--max-range-nm 60` zooms the
scope. Verified against live traffic: ~200 aircraft, 647 records
decoded off the wire across two scans, report-type mix TYP 7/5/3/2/1
consistent with the site geometries, pcaps readable by tcpdump.

## References

- EUROCONTROL ASTERIX: Part 1 framing/FSPEC (EUROCONTROL-SPEC-0149);
  Cat 048, Part 4 (…-0149-5); Cat 062, Part 9 (…-0149-9).
  https://www.eurocontrol.int/asterix
- CroatiaControl decoder: https://github.com/CroatiaControlLtd/asterix
  (its XML configs are a readable second opinion on item layouts)
- ICAO Annex 10 Vol. IV — 6-bit character set (table 3-9), Mode S /
  Mode C behavior
- Skolnik, *Introduction to Radar Systems* — radar equation (R⁴),
  4/3-Earth refraction, MTI/MDV
- WGS-84 constants: NIMA TR8350.2; ECEF/ENU derivations in any geodesy
  text or the pymap3d documentation
- RFC 1112 §6.4 (multicast IP→MAC), RFC 768 (UDP checksum 0),
  Wireshark wiki: Libpcap File Format
- adsb.lol API: https://api.adsb.lol/docs; JSON field semantics follow
  readsb/tar1090 conventions, including the `~` pseudo-address prefix
- Stone Soup: https://stonesoup.readthedocs.io
