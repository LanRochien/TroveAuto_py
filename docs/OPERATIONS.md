# TroveAutoPY 操作文档

本文档说明如何按“手动确认 + 脚本固化”的方式推进 Trove x64 只读模型。

## 1. 环境要求

- Windows
- 64 位 Python 3.11+
- 以可读取目标进程的权限运行终端

确认 Python 是 64 位：

```powershell
python -c "import ctypes; print(ctypes.sizeof(ctypes.c_void_p))"
```

输出必须是：

```text
8
```

## 2. 运行单元测试

```powershell
cd D:\code\trove\TroveAutoPY
$env:PYTHONPATH="D:\code\trove\TroveAutoPY\src"
$env:PYTHONDONTWRITEBYTECODE="1"
python -m unittest discover -s tests -v
```

如果 PowerShell 禁止执行 `.ps1` 脚本，使用：

```powershell
cmd /c run_tests.cmd
```

预期结果：

```text
Ran 9 tests
OK
```

## 3. 任务与测试对应关系

| 任务 | 实现位置 | 测试 |
|---|---|---|
| 完成 64 位 `ProcessMemory` | `src/troveautopy/core/memory.py` | 间接由 resolver/world 测试覆盖；真实进程需手动运行 probe |
| 完成模块基址读取 | `ProcessMemory.module_info()` | `test_resolver.py` 使用 fake module 验证接口契约 |
| 完成 AOB 扫描 | `core/pattern.py`、`ProcessMemory.aob_scan*()` | `test_pattern.py` |
| 完成 RIP-relative 解析 | `core/resolver.py` | `test_resolver.py::test_pattern_resolver_rip_relative` |
| 找到实体列表 | `game/world.py` | `test_world_entity.py::test_hash_list_info` |
| 做只读实体浏览器 | `cli/probe.py` | `test_world_entity.py` 覆盖核心遍历；真实显示需手动运行 probe |
| 建立 `Entity` 对象模型 | `game/entity.py` | `test_world_entity.py::test_iter_entities_reads_bucket_chain_and_fields` |
| 建立 `Player` 对象模型 | `game/player.py` | 当前为预留空模型，确认玩家链后补测试 |

## 4. 第一次真实进程验证

启动 Trove 后运行：

```powershell
$env:PYTHONPATH="D:\code\trove\TroveAutoPY\src"
python -m troveautopy.cli.probe --process Trove.exe --module Trove.exe --limit 200
```

如果结构有效，开头会看到：

```text
owner=0x... base=0x... stride=0x... count=...
```

随后会输出实体对象：

```text
53:1 obj=0x... name='npc/...' pos=... hp=... scale=... level=...
```

字段含义：

- `53:1` 表示 `bucket index : chain depth`，不是地图区块坐标。
- `obj` 是实体 object 地址。
- `name` 来自 `[[object + 0x98] + 0x0]`。
- `pos` 来自 `[[object + 0x130] + 0x8] + 0xD0`。
- `hp` 来自 `[[object + 0x130] + 0x108] + 0xD8`。
- `level` 仍是候选值。

只看怪物：

```powershell
python -m troveautopy.cli.probe --prefix npc/ --limit 500
```

## 5. 如何判断实体结构是否跑通

至少满足：

1. `owner/base/stride/count` 都不是 0。
2. `stride` 是合理的小整数或结构跨度，不是巨大随机值。
3. 输出中能看到 `npc/`、`portal_`、`placeable/`、`abilities/` 等名称。
4. 站在不同位置或切地图后，`pos` 有合理坐标。
5. `health` 对普通怪和 Boss 有明显差异。
6. `scale` 对普通怪和 Boss 有合理差异。
7. `level` 如果经常为 0 或随机大数，就暂时不要用于逻辑判断。

## 6. 如何继续找玩家坐标

当前 `Player` 模型还没有固化，因为玩家专用 base/offset 需要单独确认。推荐流程：

1. 用内存工具搜索当前玩家坐标，类型优先尝试 `float`。
2. 移动角色，用 increased/decreased/changed 缩小候选。
3. 对候选地址查看访问/写入指令。
4. 反推玩家结构或坐标组件基址。
5. 把候选链写入 `game/player.py`。
6. 新增 `tests/test_player.py`，用 `SparseMemory` 模拟该链。

测试要求：

- 能读取 `x/y/z`。
- 指针链必须按 64 位读取。
- 坐标异常值要返回 `None` 或被过滤。

## 7. 如何继续找血量

玩家血量和实体血量不要混为一谈。

实体血量当前候选：

```text
health = [[object + 0x130] + 0x108] + 0xD8
```

玩家血量建议单独确认：

1. 搜索当前玩家血量。
2. 受伤/回血后筛选。
3. 确认类型是 `double` 还是 `float`。
4. 反推玩家 base 和字段偏移。
5. 写入 `PlayerSnapshot.health`。
6. 增加单元测试。

## 8. 如何继续找相机方向

相机字段通常需要人工观察：

1. 搜索变化的 `float`。
2. 原地转动视角。
3. 筛选随 yaw/pitch 或方向向量变化的地址。
4. 对候选地址查看访问指令。
5. 反推相机组件基址。
6. 写入 `PlayerSnapshot.camera`。
7. 增加单元测试。

## 9. 修改偏移后如何测试

偏移集中在：

```text
src/troveautopy/game/offsets.py
```

每次修改后运行：

```powershell
python -m unittest discover -s tests -v
```

如果只是改真实游戏偏移，也要同步更新 `tests/test_world_entity.py` 中的模拟布局，保证测试描述的结构和代码一致。

## 10. 当前边界

当前工程只做只读验证，不包含：

- 写坐标
- 自动瞄准
- 自动传送
- 内存补丁
- 远程代码注入
- 绕过检测

等只读对象模型稳定后，再决定是否增加写入功能。
