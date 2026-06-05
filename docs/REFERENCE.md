# TroveAutoPY Reference Notes
## About The Project

This repository is a **Python migration** of the Improved  **AutoTrove** project by Lan. 


### Reference
- **Original Project:** [[AutoTrove by Angels-D](https://github.com/Angels-D/TroveAuto)]
- **Improved Version:** [[AutoTrove by 42](https://github.com/FourTwooo/TroveAuto)]



### The current focus is read-only reverse engineering support:

- open and read a 64-bit Trove process
- resolve module bases and RIP-relative addresses
- scan AOB signatures
- discover the local player from a global entry
- enumerate world entities from the hash bucket list
- read local player name, position, camera vector, scale, and health
- provide small CLI probes for repeatable validation



## Current Status

The project has moved from "find the player through hash list heuristics" to a stricter model:

```text
local player discovery must come from the local-player global entry
hash list traversal is only used for world entities and target scanning
```

The current local player model is:

```text
local_parent = [resolved local-parent global slot]
player_obj   = first valid pointer from:
               [local_parent + 0xAF0]
               [local_parent + 0xB70]
               [local_parent + 0xE50]
               [local_parent + 0x250]

component_vector = [player_obj + 0x130]
transform        = [component_vector + 0x8]

position = transform + 0xD0
scale    = transform + 0x178
camera   = player_obj + 0x300
name     = [[player_obj + 0x2C8] as c-string]
```

The local-parent global slot is resolved by AOB at startup:

```text
long local-parent pattern first
medium local-parent pattern fallback
failure raises an error for upper-level handling
```


## Local Player Health

Local-player health does not use the normal entity health chain:

```text
[[player_obj + 0x130] + 0x108] + 0xD8
```

That chain reads `0` for the local player. The validated local-player health path is a global health chain.

The preferred update-resistant path is:

```text
1. AOB scan a small getter:

   48 8B 05 ?? ?? ?? ?? C3 CC CC CC CC CC CC CC CC
   48 89 5C 24 08 48 89 7C 24 10 55 48 8B EC 48 83

2. Resolve the RIP-relative operand from:

   mov rax,[rip+disp32]

3. Treat that resolved address as the health root static slot.

4. Resolve:

   health_addr =
     [[[[[health_root_slot] + 0x28] + 0x90] + 0x130] + 0xD8] + 0x5F8

5. Read:

   current_health = [health_addr]
   max_health     = [health_addr + 0x8]
```

Validated fallback chains are also kept in `PlayerOffsets.health_chains`.

## Verified Fields

Current read-only local-player fields:

```text
player object
player name
position
scale
camera direction vector
camera vector length
current health
max health
health address
```

Current world entity fields:

```text
entity object
entity name
position
scale
normal entity health candidate
level candidate
```

## Useful Commands

Run tests:

```powershell
cd D:\code\trove\TroveAutoPY
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Probe the local player:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_player --process Trove_x64.exe --module Trove_x64.exe
```

Expected output includes:

```text
player_obj=...
source=global
name='...'
local_parent=...
local_object_slot=...
pos=...
scale=0.500
health=current/max
health_addr=...
camera=...
camera_len=1.000000
```

Probe local-player field candidates:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_player_fields --process Trove_x64.exe --module Trove_x64.exe
```

Verify CE pointer-scan sqlite results:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.verify_pointer_scan D:\code\trove\ptr\r1.sqlite --only-module Trove_x64.exe --show-all
```

Probe target selection summary:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_target --process Trove_x64.exe --module Trove_x64.exe
```

Print all scanned world entities:

```powershell
.venv\Scripts\python.exe -m troveautopy.cli.probe_target --process Trove_x64.exe --module Trove_x64.exe --list
```

## Project Structure

```text
TroveAutoPY/
|-- src/troveautopy/
|   |-- core/
|   |   |-- memory.py      # Windows process memory reader, module listing, AOB scan
|   |   |-- pattern.py     # AOB parser and byte matching
|   |   `-- resolver.py    # static offsets, pointer chains, RIP-relative resolver
|   |-- game/
|   |   |-- offsets.py     # validated and candidate Trove x64 offsets
|   |   |-- entity.py      # world entity readers
|   |   |-- world.py       # hash bucket traversal
|   |   |-- player.py      # strict global local-player model
|   |   `-- scanner.py     # read-only scan helpers
|   |-- targeting/
|   |   |-- geometry.py
|   |   |-- rules.py
|   |   `-- finder.py
|   `-- cli/
|       |-- probe_player.py
|       |-- probe_player_fields.py
|       |-- probe_player_global.py
|       |-- probe_target.py
|       |-- verify_pointer_scan.py
|       `-- probe.py
|-- tests/
`-- docs/
```

## Tests

Current test coverage includes:

- AOB token parsing and wildcard matching
- RIP-relative resolver behavior
- 64-bit pointer-chain resolution
- local-player global discovery
- no hash-list fallback for local-player discovery
- local-parent AOB long/medium fallback
- local-player health getter AOB resolution
- world hash-list traversal
- target selection geometry and filtering

Latest known result:

```text
Ran 23 tests
OK
```

## Next Plan

1. Add startup-level resolver caching.

   AOB scans should happen once at program startup or model initialization. Repeated player reads should reuse cached resolved addresses.

2. Continue finding and validating local-player movement fields.

   Priority fields:

   ```text
   velocity x/y/z
   movement state
   grounded / falling state if discoverable
   ```

3. Continue finding camera angle fields.

   The camera direction vector is already available at `player_obj + 0x300`. The next target is direct horizontal/vertical angle storage, if stable fields exist.

4. Improve update resistance.

   Current health root has an AOB getter. Similar AOB-based resolution should be added for other important static roots if their fixed RVAs become unreliable.

5. Separate model layers more clearly.

   Keep these concepts distinct:

   ```text
   local player global model
   world entity hash-list model
   UI/cache-derived pointer chains
   target scanning result model
   ```

6. Keep all new probes read-only.

   New reverse-engineering tools should prefer:

   ```text
   read process memory
   print candidate fields
   compare across map changes/restarts
   avoid breakpoints unless necessary
   avoid writes
   ```
