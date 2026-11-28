# Phase 1 Data Model: 基础环境准备

所有持久化均为文件：YAML 供人工维护，JSON 供程序读写。字段命名使用 `snake_case`。

## 1. EnvironmentConfig（`config/environment.yaml`）

描述运行环境与基线，是身份核验和预检的事实来源。

| 字段 | 类型 | 必填 | 说明 | 关联 |
|---|---|---|---|---|
| `schema_version` | string (`"1"`) | 是 | 配置格式版本 | — |
| `container.name` | string | 是 | 期望容器名，`cuda12_8_torch_2_9_1_core_dev` | FR-001 |
| `container.image` | string | 是 | 期望镜像引用（含 tag） | FR-001 |
| `container.image_digest` | string (`^sha256:[0-9a-f]{64}$`) | 是 | 期望镜像 digest，身份核验强制比对（章程原则 III） | FR-001 |
| `container.workspace` | string | 是 | 容器内项目根路径 | FR-002 |
| `paths.models` | string | 是 | 模型缓存根（挂载目录内） | FR-005 |
| `paths.third_party` | string | 是 | 上游代码根 | FR-004 |
| `paths.data` | string | 是 | 数据根 | FR-006 |
| `paths.results` | string | 是 | 运行产物根 | FR-012 |
| `paths.venv` | string | 是 | 额外依赖虚拟环境 | FR-008 |
| `required_packages` | list[PackageExpectation] | 是 | 镜像应提供的包及最低版本 | FR-002/FR-013 |
| `resources.min_free_disk_gb` | number | 是 | 启动前最低可用磁盘 | FR-002 |
| `resources.min_gpu_memory_mb` | number | 否 | 最低可用显存 | FR-002 |
| `network.required_hosts` | list[string] | 是 | 首次运行需可达的主机 | FR-002 |

**Validation**: 路径必须位于 `container.workspace` 之下；`container.image` 不得为 `latest`；
所有路径不得指向宿主机的项目目录之外。

## 2. AssetInventory（`assets/inventory.yaml`）

一次环境准备所需的全部资产声明。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `schema_version` | string (`"1"`) | 是 | 格式版本 |
| `defaults.model_source` | string (`"modelscope"`) | 是 | 模型类资产默认来源 |
| `assets` | list[AssetEntry] | 是 | 资产条目，`id` 全局唯一 |

### AssetEntry

| 字段 | 类型 | 必填 | 说明 | 关联 |
|---|---|---|---|---|
| `id` | string, `^[a-z0-9][a-z0-9-]*$` | 是 | 稳定标识，用于日志与锁 | FR-003 |
| `kind` | enum `code`/`model`/`dataset`/`other` | 是 | 资产类别 | FR-003 |
| `name` | string | 是 | 人类可读名 | FR-003 |
| `source.type` | enum `git`/`modelscope`/`url` | 是 | 来源类型 | FR-004/FR-005/FR-007 |
| `source.location` | string | 是 | 仓库 URL、ModelScope ID 或直链 | FR-004/FR-005 |
| `source.revision` | string | 是 | commit / branch tag / ModelScope revision；`pending` 表示待填 | FR-004/FR-005 |
| `source.subset` | list[string] | 否 | `--include` 白名单（大仓库按需下载） | FR-005 |
| `target` | string | 是 | 相对 workspace 的目标目录，必须在 config 声明根之下 | FR-003 |
| `checksum` | object | 否 | `{algo: "sha256", value: "<hex>"}`，上游提供时必填 | FR-003/FR-010 |
| `license` | string | 是 | SPDX 标识或原文 | FR-003 |
| `size_hint_gb` | number | 否 | 预估体积，用于磁盘预检 | FR-002 |
| `min_gpu_memory_mb` | number | 否 | 运行该资产所需显存 | FR-002 |
| `exception_reason` | string | 条件必填 | 当 `source.type != modelscope` 且 kind 为 model/dataset 时必填；必须与 `docs/models.md` 登记一致 | FR-007 |
| `optional` | boolean | 否 | 默认 `false`；缺失不阻塞就绪 | FR-003 |

**Validation rules**:
- `kind in {model, dataset}` 且来源非 ModelScope 时，`exception_reason` 必填，否则整体校验失败（FR-007）。
- 所有 `revision != "pending"` 且非空；任一条为 `pending` 时 `prepare` 在获取阶段前失败并列出（research #14）。
- `target` 不得越出其类别根目录；不得重复。
- `checksum.value` 必须为 64 位小写十六进制。

## 3. LockFile（`assets/inventory.lock.json`，提交入库）

记录经过一次成功获取后的权威状态，是后续运行的比对基准。

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | 格式版本 |
| `generated_at` | string (ISO-8601 UTC) | 生成时间 |
| `container.image_digest` | string | 生成时的镜像 digest |
| `entries` | map[asset_id → LockedAsset] | 每个资产的解析结果 |

### LockedAsset

| 字段 | 类型 | 说明 |
|---|---|---|
| `source_type` | string | 冗余记录，防止清单被改而锁未更新 |
| `resolved_revision` | string | 实际提交号 / revision |
| `tree_digest` | string | 目录树摘要（`sha256:` 前缀） |
| `file_count` | integer | 文件数 |
| `total_bytes` | integer | 总字节数 |
| `fetched_at` | string | 获取完成时间 |

**State**: 锁文件不存在时，首次 `prepare` 成功后创建；此后 `prepare` 只对本次实际获取或更新
的资产新增/替换条目，不改动已通过校验的条目。`refresh-lock` 用于在不重新获取的情况下手工
重算全部或指定条目（research #5）。

## 4. EnvManifest（`results/environment/<run-id>/manifest.json`）

一次运行的完整记录，机器可读（FR-012）。

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | 格式版本 |
| `run_id` | string | `<UTC yyyymmddThhmmss>-<rand4>` |
| `started_at` / `finished_at` | string | ISO-8601 UTC |
| `mode` | enum `online`/`offline` | 本次模式 |
| `result` | enum `success`/`failed` | 总体结果 |
| `git_commit` | string | 当前仓库 commit（无法解析时为 `unknown`） |
| `config_digest` | string | `config/environment.yaml` 的 SHA-256（`sha256:` 前缀） |
| `seed` | integer/string/null | 环境准备无随机过程，显式记录为 `null` |
| `container` | object | `{name, image_ref, image_digest, workspace}` |
| `packages` | list[object] | `{name, expected_min, actual, status}` |
| `assets` | list[object] | `{id, kind, source_type, location, revision, license, tree_digest, status, error?}` |
| `gpu` | object | `{name, driver_version, memory_total_mb, cuda_available}` |
| `checks` | list[ReadinessCheck] | 见下 |
| `failure` | object? | `{step, expected, actual, remediation}`（仅失败时） |
| `duration_seconds` | number | 总耗时 |

**Validation**: 成功时 `assets` 覆盖清单中所有非 optional 项且 `status=verified`；
`checks` 全为 `pass`；`failure` 不存在。失败时 `failure` 必填且 `result=failed`。

## 5. ReadinessCheck

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 稳定检查标识，如 `gpu.cuda_available` |
| `description` | string | 检查内容 |
| `status` | enum `pass`/`fail`/`skip` | 结果 |
| `expected` | string | 期望值 |
| `actual` | string | 实测值 |
| `remediation` | string? | 失败时的下一步建议 |

覆盖：镜像自带包版本、venv 额外依赖、CUDA 可用与显存、GPU 型号/驱动、每个模型摘要、
每个数据集可读、每个挂载目录可写（FR-013）。

## 6. 资产生命周期（内存状态，不持久化）

```text
declared → prechecked → fetching → fetched → verified
                                   ↘ failed → (retry on next run)
```

- `verified` 才能进入 manifest 的成功路径；
- `failed` 必须携带 `error` 并终止整体结果为失败；
- 已 `verified` 且摘要一致的资产在重跑时直接回到 `verified`，不进入 `fetching`（FR-009）。

## 7. 关系

```text
EnvironmentConfig 1 ── * AssetInventory.assets
AssetInventory    1 ── 1 LockFile（键为 asset_id）
LockFile          * ── 1 EnvManifest.assets（按 run 切片）
EnvManifest       1 ── * ReadinessCheck
```

## 8. 脱敏

manifest、报告与日志共用同一序列化出口；对 `MODELSCOPE_API_TOKEN`、`*TOKEN*`、`*SECRET*`、
`*PASSWORD*` 环境变量的值做替换为 `***`；任何 URL 中的 `user:pass@` 段必须剥离（FR-015）。
