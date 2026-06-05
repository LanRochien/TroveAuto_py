# TroveAutoPY
## About The Project

This repository is a **Python migration** of the Improved  **AutoTrove** project by Lan. 


### Reference
- **Original Project:** [[AutoTrove by Angels-D](https://github.com/Angels-D/TroveAuto)]
- **Improved Version:** [[AutoTrove by 42](https://github.com/FourTwooo/TroveAuto)]

## Current Focus

- open and read a 64-bit Trove process
- resolve module bases, pointer chains, and RIP-relative AOB targets
- discover the local player from the local-player global entry
- enumerate world entities from the hash bucket list
- read player name, position, camera vector, scale, and health
- scan nearby entities and print a best target candidate
- keep small CLI probes and tests for repeatable validation

## Quick Start

```powershell
cd D:\code\trove\TroveAutoPY
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Probe the local player:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_player --process Trove_x64.exe --module Trove_x64.exe
```

Probe local-player field candidates:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_player_fields --process Trove_x64.exe --module Trove_x64.exe
```

Probe target selection:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_target --process Trove_x64.exe --module Trove_x64.exe
```

List scanned world entities:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_target --process Trove_x64.exe --module Trove_x64.exe --list
```

Verify Cheat Engine pointer-scan sqlite results:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.verify_pointer_scan D:\code\trove\ptr\r1.sqlite --only-module Trove_x64.exe --show-all
```

The CLI probes scan the in-memory bucket table automatically. `--limit` is still available as an optional debugging override when you want to inspect only the first N buckets.

## Project Layout

```text
src/troveautopy/
|-- core/       # process memory, AOB parsing, pointer resolution
|-- game/       # Trove offsets, player/world/entity readers
|-- targeting/  # target rules, geometry, selection helpers
`-- cli/        # read-only probe commands
tests/          # unit tests for resolvers, readers, and targeting
docs/           # reference and operation notes
```

## Roadmap

- cache startup AOB resolutions instead of rescanning repeatedly
- continue validating movement and camera-angle fields
- improve update resistance for important static roots
- keep reverse-engineering probes read-only and reproducible
