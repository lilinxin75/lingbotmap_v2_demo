# CLI Contract: 基础环境准备

唯一人工入口：`scripts/bootstrap.sh`。脚本默认在宿主机执行，先用 `docker inspect` 定位并
核验容器，再把参数原样传给容器内的 `python3 -m lingbot_env`。在容器内直接执行同一脚本
等价（以 `/.dockerenv` 判定）。

## 命令

| 命令 | 作用 | 退出码 |
|---|---|---|
| `bootstrap.sh` / `bootstrap.sh prepare` | 完整流程：身份核验 → 预检 → 获取 → 依赖 → 完整性 → 就绪检查 → manifest | 0/1/2 |
| `bootstrap.sh verify` | 只做就绪检查（不联网、不获取） | 0/1 |
| `bootstrap.sh status` | 打印最近一次 manifest 摘要；无则提示 | 0/1 |
| `bootstrap.sh refresh-lock [--asset ID ...]` | 重新计算并写入锁文件（需显式人工触发） | 0/1/2 |

## 通用选项

| 选项 | 说明 |
|---|---|
| `--offline` | 禁止任何网络访问；缺失资产直接失败并列出 |
| `--json` | stdout 仅输出一个 JSON 对象；人类可读信息转 stderr |
| `--verbose` | 输出每一步的判定细节（仍遵守脱敏） |
| `--run-id <id>` | 指定运行目录名；默认自动生成 |
| `--asset <id>`（可重复） | 仅处理指定资产；`refresh-lock` 亦同 |

## 输出契约

### 人类可读（默认）

```text
[1/6] 身份核验      容器 cuda12_8_torch_2_9_1_core_dev / 镜像 ...:260209
[2/6] 资源预检      GPU 8151 MiB 可用 · 磁盘 603 GB 可用 · 挂载可写
[3/6] 资产获取      code:lingbot-map 已就绪 · model:xxx 下载中 ...
[4/6] 依赖校验      torch 2.9.1+cu128 ✓ · modelscope 1.34.0 ✓
[5/6] 完整性        inventory.lock.json 校验通过（N 项）
[6/6] 就绪检查      12/12 通过
结果: SUCCESS  清单: results/environment/20261127T123456-a1b2/manifest.json
```

失败时最后一段固定为：

```text
结果: FAILED
步骤: <step>
期望: <expected>
实际: <actual>
下一步: <remediation>
```

### `--json`

stdout 输出单个对象，字段与 `manifest.json` 顶层一致（见
`contracts/manifest.schema.json`），并增加 `schema_version`。失败时仍输出完整对象，
`result=failed` 且 `failure` 非空。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部通过 |
| 1 | 任一检查或获取失败（含身份不符、离线缺资产） |
| 2 | 参数或配置错误（清单 schema 不合法、未知命令） |

## 约束

- 同一 workspace 同时只允许一个 `prepare`/`refresh-lock` 实例（`flock`，见 research #11）。
- `prepare` 永不改写 `inventory.lock.json`；只有 `refresh-lock` 可以。
- `--json` 模式下 stdout 不得混入进度/日志，保证可被 `jq` 直接解析。
- 所有输出经过统一脱敏出口（data-model §8）。
