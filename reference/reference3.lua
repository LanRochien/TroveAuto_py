local base = getAddressSafe("Trove_x64.exe")
local owner = readPointer(base + 0x1396BC0)
local hashBase = readPointer(owner + 0xE0)
local stride = readPointer(owner + 0xE8)
local count = readPointer(owner + 0xF0)

print("=== 所有有坐标的实体：\n")

for i = 0, count - 1 do
  local node = hashBase + i * stride
  local loopCount = 0
  
  while node ~= 0 and loopCount < 50 do
    local obj = readPointer(node + 0x10)
    
    if obj ~= nil and obj ~= 0 then
      local compVec = readPointer(obj + 0x130)
      
      if compVec ~= nil and compVec ~= 0 then
        local transform = readPointer(compVec + 0x08)
        
        if transform ~= nil and transform ~= 0 then
          local x = readFloat(transform + 0xD0)
          local y = readFloat(transform + 0xD4)
          local z = readFloat(transform + 0xD8)
          
          if x ~= nil and y ~= nil and z ~= nil and x ~= 0 and y ~= 0 and z ~= 0 and
             math.abs(x) < 100000 and math.abs(y) < 100000 and math.abs(z) < 100000 then
             
            local name = "(未命名)"
            local namePtr = readPointer(obj + 0x98)
            if namePtr ~= nil and namePtr ~= 0 then
              name = readString(namePtr, 256)
              if name == nil then name = "(未命名)" end
            end
            
            print(string.format("[%2d] Obj=0x%X - %-45s X=%.2f Y=%.2f Z=%.2f Zpois=0x%X",
              i, obj, name, x, y, z, trransform + 0xD8))
          end
        end
      end
    end
    
    local nextPtr = readPointer(node + 0x00)
    if nextPtr == nil then nextPtr = 0 end
    node = nextPtr - (nextPtr % 2)
    loopCount = loopCount + 1
  end
end
