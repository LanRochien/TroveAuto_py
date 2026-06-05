local MODULE_NAME = "Trove_x64.exe"
local GLOBAL_RVA = 0x139F870
local CONTEXT_BYTES = 0x100

local ACCESSORS = {
0x7FF7E7BC4DF8,
0x7FF7E7BC4E04,
0x7FF7E7B8C5B9,
0x7FF7E7958DA2,
0x7FF7E7AB8DC4,
0x7FF7E7A17442,
0x7FF7E7980DD7,
0x7FF7E7982A62,
0x7FF7E7982A9F,
0x7FF7E7982AB7,
0x7FF7E797A5F7,
0x7FF7E79283E9,
0x7FF7E7928404,
0x7FF7E7C0B2A0,
0x7FF7E7C0A098,
0x7FF7E7C0F38B,
0x7FF7E7877125,
0x7FF7E7BE7AC1,
0x7FF7E7B28274,
0x7FF7E7AAA2D5,
0x7FF7E7AAA456


}

local CHILD_OFFSETS = {
  0xAF0,
  0xB70,
  0xE50,
  0x250,
}

local function hex(v)
  return string.format("0x%X", v)
end

local function safeReadBytes(addr, size)
  local ok, bytes = pcall(readBytes, addr, size, true)
  if ok then return bytes end
  return nil
end

local function safeReadInteger(addr)
  local ok, v = pcall(readInteger, addr)
  if ok then return v end
  return nil
end

local function readI32(addr)
  local v = safeReadInteger(addr)
  if v == nil then return nil end
  if v >= 0x80000000 then
    v = v - 0x100000000
  end
  return v
end

local function bytesToString(bytes)
  if bytes == nil then return "" end
  local out = {}
  for i = 1, #bytes do
    out[#out + 1] = string.format("%02X", bytes[i])
  end
  return table.concat(out, " ")
end

local function containsOffset(bytes, off)
  if bytes == nil then return false end

  local b1 = off & 0xFF
  local b2 = (off >> 8) & 0xFF
  local b3 = (off >> 16) & 0xFF
  local b4 = (off >> 24) & 0xFF

  for i = 1, #bytes - 3 do
    if bytes[i] == b1 and bytes[i + 1] == b2 and bytes[i + 2] == b3 and bytes[i + 3] == b4 then
      return true
    end
  end

  return false
end

local function ripMovTarget(addr)
  local b1 = readBytes(addr, 1)
  local b2 = readBytes(addr + 1, 1)
  local b3 = readBytes(addr + 2, 1)

  if b1 ~= 0x48 or b2 ~= 0x8B then
    return nil, nil
  end

  local regs = {
    [0x05] = "rax",
    [0x0D] = "rcx",
    [0x15] = "rdx",
    [0x1D] = "rbx",
    [0x35] = "rsi",
    [0x3D] = "rdi",
  }

  local reg = regs[b3]
  if reg == nil then
    return nil, nil
  end

  local disp = readI32(addr + 3)
  if disp == nil then
    return nil, nil
  end

  return addr + 7 + disp, reg
end

local moduleBase = getAddressSafe(MODULE_NAME)
if moduleBase == nil then
  print("module not found")
  return
end

local globalSlot = moduleBase + GLOBAL_RVA

print("moduleBase = " .. hex(moduleBase))
print("globalSlot = " .. hex(globalSlot))
print("")

for i, addr in ipairs(ACCESSORS) do
  local target, reg = ripMovTarget(addr)
  local context = safeReadBytes(addr, CONTEXT_BYTES)

  print(string.format("#%d code=%s rva=0x%X", i, hex(addr), addr - moduleBase))

  if target ~= nil then
    print("  loads_to=" .. reg .. " target=" .. hex(target))
  else
    print("  not recognized as RIP mov")
  end

  if target == globalSlot then
    print("  global read: yes")
  else
    print("  global read: no")
  end

  local hits = {}
  for _, off in ipairs(CHILD_OFFSETS) do
    if containsOffset(context, off) then
      hits[#hits + 1] = string.format("0x%X", off)
    end
  end

  if #hits > 0 then
    print("  nearby child offsets: " .. table.concat(hits, ", "))
  else
    print("  nearby child offsets: none")
  end

  print("  bytes:")
  print("  " .. bytesToString(context))
  print("")
end