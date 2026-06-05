
# Trove x64 Entity Hash Linked List Discovery

## 1. Purpose

This document explains how we reached the current Trove x64 entity/object collector, why the final structure is a hash linked list rather than a normal linear EntityList, and how each part of the chain was verified.

The goal was not just to get a working script. The goal was to understand the same kind of structure that the old x86 collector used:

```
for i in range(size):
node = base + i * step

while node:
next_raw = read_uint(node)
node = next_raw & 0xFFFFFFFE
```

The final x64 result is the same idea, but with 64-bit pointers and different offsets:

```text
owner = [Trove_x64.exe + 0x01396BC0]

base = [owner + 0xE0]
stride = [owner + 0xE8]
count = [owner + 0xF0]

for bucket_index in range(count):
node = base + bucket_index * stride

while node:
next_raw = [node + 0x00]
object = [node + 0x10]
node = next_raw & 0xFFFFFFFFFFFFFFFE
```

The object can then be used to read the name and position:

```text
name = [[object + 0x98] + 0x0]

component_vector_begin = [object + 0x130]
pos_object = [component_vector_begin + 0x8]
position = pos_object + 0xD0
```

---

## 2. Final Result Summary

### Global owner pointer

```text
owner = [Trove_x64.exe + 0x01396BC0]
```

Example from the confirmed log:

```text
module_base = 0x7FF711A30000
owner_global_ptr = 0x7FF712DC6BC0
owner = 0x1B371CE20A0
```

This is a direct pointer. It is not a double pointer.

```text
[module_base + 0x01396BC0] = owner
```

### Owner hash list header

The owner contains the hash list header at `owner + 0xE0`.

```text
hash_header = owner + 0xE0

[hash_header + 0x00] = base
[hash_header + 0x08] = stride
[hash_header + 0x10] = count
```

Because `hash_header = owner + 0xE0`, this can also be written as:

```text
base = [owner + 0xE0]
stride = [owner + 0xE8]
count = [owner + 0xF0]
```

Confirmed runtime values:

```text
base = 0x1B37ACA0080
stride = 0x18
count = 202
```

### Hash node layout

Each bucket is `stride` bytes, currently `0x18`.

```text
node + 0x00 = next pointer with low-bit marker
node + 0x08 = key / hash / flags-like field
node + 0x10 = object pointer
```

The important field is:

```text
object = [node + 0x10]
```

The next node is:

```text
next_node = [node + 0x00] & 0xFFFFFFFFFFFFFFFE
```

This is the x64 equivalent of the old x86 mask:

```text
old x86: next & 0xFFFFFFFE
new x64: next & 0xFFFFFFFFFFFFFFFE
```

---

## 3. Why We Did Not Search for a Normal EntityList

A normal EntityList usually means something simple like:

```text
entity_list_begin
entity_list_end
entity_count
```

or:

```text
array[i] -> entity
```

That is not what this game structure is.

The structure we found is a hash bucket table with linked collision chains:

```text
bucket[0] -> node -> maybe next node
bucket[1] -> node -> maybe next node
bucket[2] -> node -> maybe next node
...
```

This is why trying to find a classic linear EntityList would be misleading. You may find some arrays or temporary vectors, but they are not the root structure that behaves like the old collector.

The old x86 code also did not use a normal linear list. It used:

```text
base + i * step
while node:
next = [node] & ~1
```

That is hash linked list traversal, not plain array traversal.

So the correct mental model is:

```text
entity/object registry = hash bucket linked list
```

not:

```text
entity list = simple contiguous array of entities
```

---

## 4. Why This Is Not a Chunk List

This structure is not a spatial chunk list.

The bucket index is not a world chunk coordinate. For example, index `144` or `188` does not mean chunk X/Z. It is just a bucket index in a hash table.

The list contains mixed game objects:

```text
npc/...
placeable/...
portal_...
abilities/...
services/...
client/...
collections/...
```

So the current list is best described as:

```text
hash bucket linked list of game objects / entity-like objects
```

There may still be separate chunk systems elsewhere in the game for blocks, world regions, spatial partitioning, culling, or map data. But this specific structure is not that. This is the object registry/hash list we can traverse for entity-like objects.

---

## 5. Discovery Timeline

## 5.1 Starting Point: HP Update Instruction

The investigation started from a health-related instruction:

```asm
Trove_x64.exe+3276D0:
F2 48 0F 2C 8F D8 00 00 00
cvttsd2si rcx, [rdi+0xD8]
```

At runtime, `[rdi + 0xD8]` was a double HP value.

The related decompiled function was similar to:

```c
void FUN_140327680(longlong param_1) {
uVar3 = FUN_1408AFBD0(*(longlong *)(param_1 + 0x90), 1);
uVar4 = FUN_1408AC2C0(uVar3);
*(undefined8 *)(param_1 + 0xB0) = uVar4;

dVar6 = *(double *)(uVar3 + 0xD8);
*(longlong *)(param_1 + 0xA8) = (longlong)dVar6;
}
```

This told us that:

```text
tracker/self + 0x90 -> source object
source object eventually gives the HP object
HP double is at object + 0xD8
```

At that time, this was not the entity list. It was only a health/nameplate/update chain.

The important lesson was:

```text
HP chain is only the end of the chain, not the entity list root.
```

---

## 5.2 Tracking Callers with Frida

We used Frida because Ghidra showed multiple references and the static view alone was not enough.

The first goal was to answer:

```text
Who calls this update path?
Which object is being passed around?
Is this player or only non-player entities?
```

The Frida hook captured:

```text
self = tracker object
source = [self + 0x90]
statObject = RDI
hpAddress = RDI + 0xD8
```

This confirmed the chain:

```text
tracker/self + 0x90 -> statSource-like object
```

But this still did not give the owner/list.

---

## 5.3 Testing Old Offsets: `0x58`, Name, and Position

Old x86 code used chains like:

```text
entity + 0x58 -> ...
name: 0x58, 0x64, 0x0
position: 0x58, 0xC4, 0x4, 0x80/0x84/0x88
```

We tested whether `self + 0x58` was still valid.

The result was:

```text
self + 0x58 is not stable.
```

Sometimes it looked like a pointer. Sometimes it was a scalar or text-like data. So it was rejected as a stable owner/entity pointer.

However, position eventually led to a stronger chain:

```text
statSource = [tracker + 0x90]

statSource + 0x130 -> component vector
component_vector_entry_0 + 0x8 -> posObject
posObject + 0xD0 -> position vec3
```

In practical pointer form:

```text
vector_begin = [statSource + 0x130]
posObject = [vector_begin + 0x8]
position = posObject + 0xD0
```

This was a major step because we now had a reliable position chain from the object.

---

## 5.4 Discovering the Internal Component Vector

We then traced the function that walks vectors/components. The important function was:

```text
Trove_x64.exe + 0x8B0930
```

At first, this looked like it might be the list walker, but it was only walking a component/object vector inside each `statSource`.

We verified that:

```text
statSource + 0x130 = internal vector
entry[0] -> posObject
posObject + 0xD0 = position
```

This explained why `statSource + 0x130` was useful, but it was not the global entity/object list.

So the structure at this stage was:

```text
tracker
+0x90 -> statSource
+0x130 -> internal component vector
entry[0] -> posObject
+0xD0 -> position
```

Still not the root list.

---

## 5.5 Finding the Caller Above the Component Walker

We traced the caller of `0x8B0930` and found this important return address:

```text
caller_rva = 0x918BF4
```

Then we inspected the surrounding assembly around `0x918B10`.

The relevant assembly showed:

```asm
Trove_x64.exe+918B1F - mov rax, [rcx+0x290]
Trove_x64.exe+918B26 - lea rdi, [rcx+0xE0]
...
Trove_x64.exe+918B74 - mov rax, [rdi+0x10]
Trove_x64.exe+918B7D - dec rax
Trove_x64.exe+918B80 - imul rax, [rdi+0x08]
Trove_x64.exe+918B85 - add rax, [rdi]
...
Trove_x64.exe+918BA0 - mov rbx, [rbx+0x10]
...
Trove_x64.exe+918BDF - mov rcx, rbx
Trove_x64.exe+918BE2 - call qword ptr [rax+0x88]
Trove_x64.exe+918BEB - mov rcx, rbx
Trove_x64.exe+918BEE - call qword ptr [rax+0x90]
```

This was the key moment.

The game itself was doing:

```text
rdi = owner + 0xE0
count = [rdi + 0x10]
stride = [rdi + 0x08]
base = [rdi + 0x00]
node/object = [rbx + 0x10]
```

That proved the list header layout:

```text
owner + 0xE0:
+0x00 = base
+0x08 = stride
+0x10 = count
```

It also proved the object field:

```text
node + 0x10 = object
```

This is where `0x10` came from. It was not guessed. It came directly from the game assembly:

```asm
mov rbx, [rbx+0x10]
```

---

## 5.6 Capturing the Owner from `0x918B10`

At function start:

```text
Trove_x64.exe + 0x918B10
```

The register `RCX` was the owner object.

So we hooked it and captured:

```text
owner = RCX
```

The captured owner was:

```text
owner = 0x1B371CE20A0
```

Then reading the struct produced:

```text
header = owner + 0xE0 = 0x1B371CE2180
base = [owner + 0xE0] = 0x1B37ACA0080
stride = [owner + 0xE8] = 0x18
count = [owner + 0xF0] = 202
```

At this point, we had a working struct reader, but it still depended on hooking `0x918B10` once to capture the owner.

---

## 5.7 Finding the Global Owner Pointer

After that, we searched for where the owner pointer is stored and found:

```text
Trove_x64.exe + 0x01396BC0 -> owner
```

The test confirmed:

```text
module_base = 0x7FF711A30000
owner_global_ptr = 0x7FF712DC6BC0
owner = 0x1B371CE20A0
```

The important verification was:

```text
owner_mode = direct
```

Meaning:

```text
owner = [module_base + 0x01396BC0]
```

not:

```text
owner = [[module_base + 0x01396BC0]]
```

This allowed us to remove the hook completely and make a pure struct-based collector.

---

## 5.8 Confirming the Hash Linked List Behavior

The struct collector produced values like:

```text
buckets_visited = 202
nodes_visited = 227
```

The node count being greater than the bucket count is strong evidence of linked chains/collisions.

A normal array would usually have:

```text
nodes_visited == buckets_visited
```

But here we had:

```text
nodes_visited > buckets_visited
```

and rows with `depth = 1`, for example:

```text
idx 65 depth 1
idx 85 depth 1
idx 88 depth 1
idx 106 depth 1
idx 141 depth 1
idx 164 depth 1
idx 167 depth 1
```

That confirms the traversal is not just an array scan. It is:

```text
bucket -> linked node -> linked node ...
```

This matches the old x86 collector's behavior.

---

## 6. Current List Type

The current structure is best described as:

```text
hash bucket linked list of game objects / entity-like objects
```

It is not a normal vector and not a spatial chunk list.

### Header

```text
owner + 0xE0:
+0x00 = bucket base pointer
+0x08 = bucket stride / node stride
+0x10 = bucket count
```

### Bucket / node

```text
node + 0x00 = next pointer with low-bit marker
node + 0x08 = key/hash/flags-like field
node + 0x10 = object pointer
```

### Traversal

```text
node = base + index * stride

while node:
next_raw = [node + 0x00]
object = [node + 0x10]
node = next_raw & ~1
```

---

## 7. Final Object Chains

### Object pointer from node

```text
object = [node + 0x10]
```

### Name chain

Confirmed:

```text
name = [[object + 0x98] + 0x0]
```

In the Python collector this is represented as:

```python
NAME_CHAINS = [
[0x98, 0x0],
]
```

### Position chain

Confirmed:

```text
component_vector_begin = [object + 0x130]
posObject = [component_vector_begin + 0x8]
position = posObject + 0xD0
```

In list form:

```python
POSITION_OWNER_CHAIN = [0x130, 0x8]
POSITION_VALUE_CHAIN = [0xD0]
```

### Position fields

```text
x = float[posObject + 0xD0]
y = float[posObject + 0xD4]
z = float[posObject + 0xD8]
```

---

## 8. Mapping Old x86 Collector to New x64 Collector

### Old x86

```python
world = get_address(module, [0x10FA5AC, 0x0])
node_info = get_address(world, [0x7C])

base = read_uint(node_info + 0x0)
step = read_uint(node_info + 0x4)
size = read_uint(node_info + 0x8)

for i in range(size):
node = base + i * step

while node:
next_raw = read_uint(node)
node = next_raw & 0xFFFFFFFE
```

### New x64

```python
owner = read_ptr(module_base + 0x01396BC0)

base = read_ptr(owner + 0xE0)
stride = read_u64(owner + 0xE8)
count = read_u64(owner + 0xF0)

for i in range(count):
node = base + i * stride

while node:
next_raw = read_ptr(node + 0x00)
object = read_ptr(node + 0x10)
node = next_raw & 0xFFFFFFFFFFFFFFFE
```

### Conceptual mapping

```text
old base_addr = new [owner + 0xE0]
old step = new [owner + 0xE8]
old size = new [owner + 0xF0]
old node = new node
old next & ~1 = new next_raw & ~1
new object = [node + 0x10]
```

---

## 9. Why the HP Chain Was Useful but Not the Final List

The HP chain gave us a reliable starting point because it touched many non-player entities.

We saw:

```text
tracker + 0x90 -> statSource/object-like pointer
HP double at some downstream object + 0xD8
```

But that was only a runtime update chain. It did not directly expose the root registry.

The HP chain helped us identify object relationships:

```text
tracker -> statSource -> component vector -> posObject
```

Then tracing who updates/walks those objects led us upward to:

```text
0x918B10 -> owner + 0xE0 hash list
```

So the HP instruction was the entry point into the investigation, not the final entity list.

---

## 10. Why the Current Collector Works

The current collector works because it uses the same data layout the game uses in assembly.

The assembly showed:

```asm
lea rdi, [rcx+0xE0]
mov rax, [rdi+0x10]
imul rax, [rdi+0x08]
add rax, [rdi]
mov rbx, [rbx+0x10]
```

The collector does the same thing:

```python
owner = read_ptr(module_base + 0x01396BC0)
base = read_ptr(owner + 0xE0)
stride = read_u64(owner + 0xE8)
count = read_u64(owner + 0xF0)

node = base + index * stride
object = read_ptr(node + 0x10)
```

Then it follows the linked chain:

```python
next_raw = read_ptr(node + 0x00)
node = next_raw & 0xFFFFFFFFFFFFFFFE
```

This is why it matches the old approach instead of inventing a new list model.

---

## 11. Filtering Notes

The hash list contains more than just mobs.

Examples seen in output:

```text
npc/biped_crabwarrior
npc/depths/fish_wanderer_02
npc/pentapod_shadowcaster
placeable/refiller_healthflask_interactive
portal_dungeonbasic
custom_heads_service
client/flatlands
/kiwi/bin/server_data/scenario/services/...
```

So if the goal is AutoAim or mob ESP, filter by name:

```python
name.startswith("npc/")
```

If the goal is general ESP, keep more categories:

```python
name.startswith("npc/")
name.startswith("placeable/")
name.startswith("portal")
name.startswith("collections/")
name.startswith("abilities/")
```

If the goal is only visible or meaningful entities, also filter out zero positions:

```python
not (x == 0.0 and y == 0.0 and z == 0.0)
```

---

## 12. Final Confirmed Offsets

```text
Global owner:
Trove_x64.exe + 0x01396BC0 -> owner

Owner:
owner + 0xE0 -> base
owner + 0xE8 -> stride
owner + 0xF0 -> count

Node:
node + 0x00 -> next pointer with low-bit marker
node + 0x10 -> object

Object:
object + 0x98 -> name pointer
object + 0x130 -> component vector begin

Component vector:
[object + 0x130] + 0x8 -> posObject

Position object:
posObject + 0xD0 -> x
posObject + 0xD4 -> y
posObject + 0xD8 -> z
```

---

## 13. Final Mental Model

The correct mental model is:

```text
Trove_x64.exe + 0x01396BC0
-> owner / world-like object
+0xE0 -> hash list header
+0x00 -> bucket base
+0x08 -> bucket stride
+0x10 -> bucket count

bucket = base + index * stride
+0x00 -> next linked node
+0x10 -> object

object
+0x98 -> name pointer
+0x130 -> component vector

component vector entry 0
+0x8 -> posObject

posObject
+0xD0 -> position vec3
```

Short version:

```text
The game does not expose a simple EntityList here.
It stores objects in a hash bucket linked list.
We discovered the owner from the game update flow, verified the list header from assembly, confirmed the node layout from traversal results, then replaced the hook with a direct global pointer to owner.