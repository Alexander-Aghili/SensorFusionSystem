# ssatc wire format — ASTERIX Cat 048 / Cat 062 profile

This document locks down exactly which ASTERIX data items ssatc populates,
how each one is encoded, and the conventions both encoders (the Stone Soup
Cat 048 writer and the C engine's Cat 062 encoder) and the C engine's
Cat 048 decoder must agree on. The binary fixtures in
`tests/asterix_fixtures/` are the executable form of this document: every
conforming encoder must reproduce them byte-for-byte from the `build`
parameters in `manifest.json`, and every conforming decoder must recover
the `decoded` values.

## References

- **Cat 048** — EUROCONTROL-SPEC-0149-5, *ASTERIX Part 4, Category 048:
  Monoradar Target Reports*, ed. 1.30. Data item definitions in §5.2,
  standard UAP in §5.4.
- **Cat 062** — EUROCONTROL-SPEC-0149-9, *ASTERIX Part 9, Category 062:
  SDPS Track Messages*, ed. 1.18. Data item definitions in §5.2, UAP in
  §5.4.
- **Framing** — EUROCONTROL-SPEC-0149, *ASTERIX Part 1: All Purpose
  Structured EUROCONTROL Surveillance Information Exchange*, ed. 2.4
  (data block / record / FSPEC structure, §4).
- Independent validation decoder: CroatiaControl `asterix_decoder`
  (PyPI, 0.7.11).

## Framing and transport

- One **data block** per UDP datagram: `CAT` (1 octet) + `LEN` (2 octets,
  big-endian, total block length including the 3-octet header) + one or
  more records. Records from the same sensor scan may share a block.
- All multi-octet fields are big-endian. Signed fields are two's
  complement.
- **FSPEC**: minimal encoding — no trailing all-zero FSPEC octets; FX bit
  (bit 1) set on every FSPEC octet except the last.
- **Quantization**: engineering value → counts via round-half-even
  (IEEE 754 default, Python `round`), then masked to field width.
  Azimuth is reduced modulo 360° before quantization.
- Variable-length items (I048/020, I062/080) are emitted as their first
  part only (FX = 0). Decoders must still skip extensions if present.

## SAC / SIC registry

| SAC | SIC | System |
|-----|-----|--------|
| 25 | 1–99 | Simulated radar sites (Cat 048); SIC assigned per site in the scenario YAML |
| 25 | 100 | ssatc-fuse SDPS (Cat 062) |

SAC 25 is an arbitrary constant for this simulation; it collides with
nothing we interoperate with. Real SAC allocation is per the ASTERIX
SAC/SIC register maintained by EUROCONTROL.

## Category 048 — monoradar target reports

Emitted by the Stone Soup `PsrSsrSensor` via
`stonesoup.writer.asterix.cat048`; consumed by the C engine's decoder.

### Items populated

| FRN | Item | Name | Octets | Encoding | When present |
|-----|----------|------------------------------|--------|----------|--------------|
| 1 | I048/010 | Data Source Identifier | 2 | SAC, SIC | always |
| 2 | I048/140 | Time of Day | 3 | unsigned, LSB 1/128 s, UTC seconds since midnight | always |
| 3 | I048/020 | Target Report Descriptor | 1 | TYP(b8–6) SIM(b5) RDP(b4) SPI(b3) RAB(b2) FX(b1)=0 | always |
| 4 | I048/040 | Measured Position, Slant Polar | 4 | RHO u16, LSB 1/256 NM (max 255.996 NM); THETA u16, LSB 360/2¹⁶ ° | always |
| 5 | I048/070 | Mode-3/A Code | 2 | V(b16) G(b15) L(b14) spare(b13)=0, code b12–1 as 4 octal digits | SSR/Mode S reports with a code |
| 6 | I048/090 | Flight Level | 2 | V(b16) G(b15), FL b14–1 signed, LSB 1/4 FL | SSR/Mode S reports with Mode C / altitude |
| 8 | I048/220 | Aircraft Address | 3 | 24-bit ICAO address | Mode S reports (TYP 4–7) |
| 9 | I048/240 | Aircraft Identification | 6 | 8 chars × 6-bit IA5 subset, space-padded right | Mode S reports with known callsign |

TYP values used: 1 = single PSR, 2 = single SSR, 3 = SSR+PSR,
5 = Mode S roll-call, 7 = Mode S roll-call + PSR. RDP is always 0
(single processing chain). SIM = 1 marks synthetic/test targets injected
by a scenario; RAB = 1 marks field-monitor (fixed transponder) reports.
V bits are 0 = validated; G bits are 1 = garbled; L is 0 when the code
came from the transponder reply of this scan.

PSR-only plots (including clutter/false plots) carry FRN 1–4 only —
a one-octet FSPEC of `0xF0`.

### Items deliberately omitted

I048/130 (plot characteristics), I048/161/170/200/210 (local track
items — ssatc radars emit plots, not local tracks; tracking happens in
the SDPS), I048/042 (Cartesian position — redundant with I048/040),
I048/250 (Mode S MB data), I048/030 (warning/error conditions),
I048/230 (comms/ACAS capability). The C decoder must tolerate and skip
unknown items in incoming records by honouring the FSPEC and the
standard UAP item lengths.

### IA5 character subset (I048/240, I062/245)

Per ICAO Annex 10 vol. IV table 3-9: `A`–`Z` → 0x01–0x1A,
space → 0x20, `0`–`9` → 0x30–0x39. Callsigns shorter than 8 characters
are right-padded with spaces; anything else is a fixture-generation
error, not silently substituted.

## Category 062 — SDPS track messages

Emitted by the C engine (ssatc-fuse); the fixtures pin the encoding it
must produce.

### Items populated

| FRN | Item | Name | Octets | Encoding | When present |
|-----|----------|------------------------------|--------|----------|--------------|
| 1 | I062/010 | Data Source Identifier | 2 | SAC 25, SIC 100 | always |
| 3 | I062/015 | Service Identification | 1 | unsigned service number | always |
| 4 | I062/070 | Time of Track Information | 3 | unsigned, LSB 1/128 s, UTC seconds since midnight | always |
| 5 | I062/105 | Calculated Position, WGS-84 | 8 | lat, lon each s32, LSB 180/2²⁵ ° | always |
| 6 | I062/100 | Calculated Track Position, Cartesian | 6 | X, Y each s24, LSB 0.5 m | always |
| 7 | I062/185 | Calculated Track Velocity, Cartesian | 4 | Vx, Vy each s16, LSB 0.25 m/s | always |
| 9 | I062/060 | Track Mode 3/A Code | 2 | V(b16) G(b15) CH(b14) spare(b13)=0, code b12–1 octal | track has a correlated code |
| 10 | I062/245 | Target Identification | 7 | STI(b8–7) + 6 spare, then 8 chars × 6-bit IA5 | track has a correlated callsign |
| 12 | I062/040 | Track Number | 2 | u16 | always |
| 13 | I062/080 | Track Status | 1 | MON(b8) SPI(b7) MRH(b6) SRC(b5–3) CNF(b2) FX(b1)=0 | always |
| 17 | I062/136 | Measured Flight Level | 2 | s16, LSB 1/4 FL | track has Mode C |
| 19 | I062/135 | Calculated Track Barometric Altitude | 2 | QNH(b16), altitude b15–1 signed, LSB 1/4 FL | track has Mode C |
| 20 | I062/220 | Calculated Rate of Climb/Descent | 2 | s16, LSB 6.25 ft/min | track has a vertical-rate estimate |

I062/100 X/Y are relative to the SDPS system reference point declared in
the scenario YAML. CNF = 0 means confirmed, 1 tentative. SRC is the
source of *geometric* altitude for I062/130; since ssatc computes no
geometric altitude it stays 0 (no source). MON = 1 flags a track updated
by a single sensor. STI = 0: callsign downlinked from the target.

### Items deliberately omitted

I062/210 (calculated acceleration), I062/290/295 (per-sensor data ages),
I062/130 (geometric altitude), I062/200 (mode of movement), I062/380
(aircraft-derived data — the fused identity already flows via 060/245),
I062/270 (target size), I062/500 (accuracies) — candidates for later
phases; adding any of them is a fixture-set extension, not a breaking
change, because decoding is FSPEC-driven.

## Fixtures

`tests/generate_fixtures.py` hand-encodes every fixture with standalone
struct/bit arithmetic, fully independent of the Stone Soup writer and
the C engine. `tests/asterix_fixtures/manifest.json` lists, per fixture:
the file, category, `build` (engineering-unit constructor parameters)
and `decoded` (expected values as reported by `asterix_decoder`).

Conformance obligations:

1. `asterix_decoder` must decode every fixture to its `decoded` values
   (`tests/test_fixtures_decode.py`).
2. The Stone Soup Cat 048 writer, fed each Cat 048 `build`, must emit a
   byte-identical data block (`tests/test_cat048_writer.py`).
3. The C engine's Cat 048 decoder, fed each Cat 048 fixture, must
   recover the `decoded` values (Phase E).
4. The C engine's Cat 062 encoder, fed each Cat 062 `build`, must emit a
   byte-identical data block (Phase E).

Edge cases pinned by the fixture set: zero and maximum range, azimuth 0°
and one-LSB-below-360°, midnight and one-LSB-below-midnight times,
negative flight levels, Mode 3/A codes 0000 and 7777, garbled/unvalidated
codes, SPI, simulated and fixed-transponder reports, multi-record data
blocks, southern/western hemisphere positions, negative Cartesian
coordinates and velocities at the s16 rails, track numbers 0 and 65535,
tentative and monosensor track status.
