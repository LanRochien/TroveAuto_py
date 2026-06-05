-- 改进版自动寻址：未命名 + 有摄像机向量 = 玩家
local base = getAddressSafe("Trove_x64.exe")
if not base or base == 0 then
    print("错误：无法获取进程基地址")
    return
end

local owner = readPointer(base + 0x1396BC0)
if not owner or owner == 0 then
    print("错误：owner 指针无效")
    return
end

local hashBase = readPointer(owner + 0xE0)
if not hashBase or hashBase == 0 then
    print("错误：hashBase 指针无效")
    return
end

local stride = readPointer(owner + 0xE8)
if not stride or stride == 0 then
    print("错误：stride 为 0")
    return
end

local count = readPointer(owner + 0xF0)
if not count or count <= 0 then
    print("错误：count 无效")
    return
end

local maxIterations = math.min(count, 500)
for i = 0, maxIterations - 1 do
    local node = hashBase + i * stride
    local loopCount = 0
    local maxChainLength = 20

    while node ~= 0 and loopCount < maxChainLength do
        local ok, obj = pcall(readPointer, node + 0x10)
        if ok and obj and obj ~= 0 then
            local namePtr = readPointer(obj + 0x98)
            local name = "(未命名)"
            if namePtr and namePtr ~= 0 then
                local nameOk, str = pcall(function() return readString(namePtr, 64) end)
                if nameOk and str then name = str end
            end

            if name == "(未命名)" then
                local compOk, compVec = pcall(readPointer, obj + 0x130)
                if compOk and compVec and compVec ~= 0 then
                    local transOk, transform = pcall(readPointer, compVec + 0x08)
                    if transOk and transform and transform ~= 0 then
                        local xOk, x = pcall(readFloat, transform + 0xD0)
                        local yOk, y = pcall(readFloat, transform + 0xD4)
                        local zOk, z = pcall(readFloat, transform + 0xD8)
                        if xOk and yOk and zOk and x and x ~= 0 then
                            local camXOk, camX = pcall(readFloat, obj + 0x300)
                            local camYOk, camY = pcall(readFloat, obj + 0x304)
                            local camZOk, camZ = pcall(readFloat, obj + 0x308)

                            if camXOk and camYOk and camZOk then
                                local camLen = math.sqrt(camX*camX + camY*camY + camZ*camZ)
                                if camLen > 0.9 and camLen < 1.1 then
                                    print(string.format("找到玩家! object = 0x%X, 坐标 = (%.2f, %.2f, %.2f), camLen = %.4f", obj, x, y, z, camLen))
                                    return obj
                                end
                            end
                        end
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
print("未找到玩家")

