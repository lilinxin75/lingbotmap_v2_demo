# Tasks: 基础环境准备

**Input**: Design documents from `/specs/001-base-env-bootstrap/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: 包含测试任务。章程 IV（测试先行）与 plan.md 的测试策略要求单元与集成测试，测试先于实现编写并应先失败。

**Organization**: 任务按用户故事分组，每个故事可独立实现与验证。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可并行（不同文件、无未完成依赖）
- **[Story]**: 所属用户故事（US1/US2/US3）
- 每个任务包含明确文件路径

## Path Conventions

单项目结构：`src/lingbot_env/`、`tests/`、`scripts/`、`config/`、`assets/` 位于仓库根目录。
字段约束以 `data-model.md` 为唯一来源，任务中按 `Entity.field` 引用。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 项目初始化与基础结构。先建目录，其余文件可并行编写。

- [x] T001 建立项目目录结构（`src/lingbot_env/`、`scripts/`、`config/`、`assets/`、`docs/`、`tests/{unit,integration,contract}/`）并完善根 `.gitignore`（忽略 `models/`、`third_party/`、`data/`、`results/`、`.venv/`）
- [x] T002 [P] 创建 `config/environment.yaml`：容器名 `cuda12_8_torch_2_9_1_core_dev`、镜像引用与 digest、路径与资源阈值，字段遵循 `data-model.md` 的 `EnvironmentConfig.container.name`、`EnvironmentConfig.container.image`、`EnvironmentConfig.container.image_digest`、`EnvironmentConfig.container.workspace`、`EnvironmentConfig.paths.models`、`EnvironmentConfig.paths.third_party`、`EnvironmentConfig.paths.data`、`EnvironmentConfig.paths.results`、`EnvironmentConfig.paths.venv`、`EnvironmentConfig.required_packages`、`EnvironmentConfig.resources.min_free_disk_gb`、`EnvironmentConfig.resources.min_gpu_memory_mb`、`EnvironmentConfig.network.required_hosts`
- [x] T003 [P] 创建 `assets/inventory.yaml`，登记两条资产：代码 `https://github.com/Robbyant/lingbot-map-v2` @ `078b54485830c74ab1d3797667073e3e8353f3b9` → `third_party/lingbot-map-v2`；模型 `Robbyant/lingbot-map-v2` @ `984dcffb664bcd6deabb61645ab9cbb4b0ef7b8d` → `models/Robbyant/lingbot-map-v2`，含上游 SHA-256 `d3ae62a09d3caaeb0947c4372f6fb23a4c0e85304867fa9702948ba030310e27`；字段遵循 `data-model.md` 的 `AssetInventory.assets`、`AssetEntry.source.type`、`AssetEntry.source.location`、`AssetEntry.source.revision`、`AssetEntry.target`、`AssetEntry.checksum`、`AssetEntry.license`、`AssetEntry.size_hint_gb`、`AssetEntry.min_gpu_memory_mb`、`AssetEntry.exception_reason`
- [x] T004 [P] 创建 `docs/models.md`，记录代码与模型的来源、不可变版本、许可证（CC BY-NC 4.0、DINOv3、FAIR Noncommercial Research License）与非商用提示
- [x] T005 [P] 创建 `requirements.lock`，固定 `einops==0.8.2`、`flashinfer-python==0.7.6` 及解析出的传递依赖版本，仅用于补齐缺失核心依赖
- [x] T006 [P] 创建 `pyproject.toml`（`src` 布局、包名 `lingbot_env`、无新增运行时依赖）与 `src/lingbot_env/__init__.py`
- [x] T007 [P] 将 `specs/001-base-env-bootstrap/contracts/inventory.schema.json` 与 `manifest.schema.json` 复制到 `src/lingbot_env/schemas/`，作为运行时校验依据
- [x] T008 [P] 创建 `README.md` 骨架：环境基线表、一条命令的快速开始、产物路径

**Checkpoint**: 目录与声明文件就绪，可开始基础组件实现。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 所有用户故事共享的类型、校验、序列化与入口骨架。**完成前不得开始故事实现。**

- [x] T009 实现 CLI 骨架与子命令路由（`prepare`/`verify`/`status`/`refresh-lock`）、退出码 0/1/2，见 `contracts/cli.md`，文件 `src/lingbot_env/cli.py` 与 `src/lingbot_env/__main__.py`
- [x] T010 实现配置加载与校验 `src/lingbot_env/config.py`（`EnvironmentConfig` 全部字段；路径必须位于 workspace 之下、镜像不得为 `latest`、`EnvironmentConfig.container.image_digest` 必须符合 `^sha256:[0-9a-f]{64}$`）
- [x] T011 实现清单加载与 JSON Schema 校验 `src/lingbot_env/inventory.py`（`AssetInventory.assets`、`AssetEntry.id` 正则、`AssetEntry.kind`、`AssetEntry.name`、`AssetEntry.target` 前缀、`AssetEntry.source.revision` 非 `pending`、`AssetEntry.exception_reason` 条件必填、`AssetEntry.optional`、`AssetEntry.checksum.value` 64 位十六进制）
- [x] T012 实现目录树摘要 `src/lingbot_env/integrity.py`（按相对路径排序，对 `sha256(path)+sha256(file)` 再哈希，输出 `sha256:` 前缀，对应 `LockedAsset.tree_digest`）
- [x] T013 实现统一序列化与脱敏出口 `src/lingbot_env/report.py`（`data-model.md §8`：令牌/密钥环境变量值替换为 `***`，剥离 URL 凭据段）
- [x] T014 实现运行目录与 manifest 骨架 `src/lingbot_env/manifest.py`（`EnvManifest.run_id` 格式 `^[0-9]{8}T[0-9]{6}-[a-z0-9]{4}$`、`EnvManifest.started_at`/`finished_at`、`EnvManifest.mode`、`EnvManifest.result`）
- [x] T015 实现 `flock` 非阻塞并发保护 `src/lingbot_env/locking.py`（锁文件 `results/environment/.bootstrap.lock`）
- [x] T016 实现宿主入口 `scripts/bootstrap.sh`：解析子命令与选项、`docker inspect` 核验、`docker exec` 执行、容器内直接运行的分支
- [x] T017 实现统一错误对象 `src/lingbot_env/errors.py`（`EnvManifest.failure` 的 `step`/`expected`/`actual`/`remediation`）
- [x] T018 编写基础组件单元测试 `tests/unit/test_config.py`、`tests/unit/test_inventory.py`、`tests/unit/test_integrity.py`、`tests/unit/test_redaction.py`，先失败后实现

**Checkpoint**: 基础组件可用，三个用户故事可并行开发。

---

## Phase 3: User Story 1 - 一条命令把测试环境准备就绪 (Priority: P1) 🎯 MVP

**Goal**: 在指定容器内执行唯一入口，完成身份核验、预检、代码/模型获取、缺失依赖安装、完整性校验与就绪检查。

**Independent Test**: 清空 `models/` 后执行 `scripts/bootstrap.sh`，再断网执行 `scripts/bootstrap.sh verify --offline`；两步均退出码 0，manifest 生成且资产校验一致。

### Tests for User Story 1 ⚠️

- [x] T019 [P] [US1] 集成测试：首次准备成功路径（伪造 `file://` 资产源与假 `modelscope` 命令）`tests/integration/test_prepare_first_run.py`
- [x] T020 [P] [US1] 单元测试：容器名/镜像不匹配时在任何下载前失败，`tests/unit/test_identity.py`
- [x] T021 [P] [US1] 单元测试：预检覆盖 GPU、磁盘、挂载可写、依赖存在、主机可达，`tests/unit/test_preflight.py`

### Implementation for User Story 1

- [x] T022 [US1] 实现身份核验 `src/lingbot_env/identity.py`：经 docker socket 校验 `EnvironmentConfig.container.name`、`EnvironmentConfig.container.image` 与 `EnvironmentConfig.container.image_digest`，记录 `EnvManifest.container.image_digest`；socket 不可用时失败关闭
- [x] T023 [US1] 实现资源预检 `src/lingbot_env/preflight.py`：GPU 可用与 `EnvironmentConfig.resources.min_gpu_memory_mb`、磁盘 `EnvironmentConfig.resources.min_free_disk_gb`、`EnvironmentConfig.paths.*` 可写、`EnvironmentConfig.required_packages` 可导入、`EnvironmentConfig.network.required_hosts` 可达；失败输出 `ReadinessCheck.remediation`
- [x] T024 [US1] 实现本地模型缓存导入 `src/lingbot_env/import_cache.py` 与 `scripts/bootstrap.sh` 调用：宿主机 `~/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2` 存在且 `AssetEntry.target` 缺失时先查磁盘再 `cp -a`，不覆盖已有完整目录
- [x] T025 [US1] 实现代码获取 `src/lingbot_env/fetch.py`：GitHub 来源按 `AssetEntry.source.revision` 下载 tarball（带重试），其他 git 来源执行 clone + `checkout --detach`；校验来源标记或 HEAD 等于 revision；检测并拒绝 Git LFS 指针文件
- [x] T026 [US1] 实现模型获取 `src/lingbot_env/fetch.py`：`modelscope download --model <AssetEntry.source.location> --revision <AssetEntry.source.revision> --local_dir <staging>`，支持 `AssetEntry.source.subset` 的 `--include`；下载完成后原子替换 `AssetEntry.target`
- [x] T027 [US1] 实现上游校验 `src/lingbot_env/integrity.py`：按 `AssetEntry.checksum` 与资产内 `SHA256SUMS` 双重校验 `model_weights.pt`，失败即判未就绪
- [x] T028 [US1] 实现依赖补装 `src/lingbot_env/packaging.py`：创建 `.venv --system-site-packages`（`EnvironmentConfig.paths.venv`），仅在缺失时按 `requirements.lock` 安装，绝不重装或升级镜像已有包
- [x] T029 [US1] 实现就绪检查 `src/lingbot_env/readiness.py`：`import lingbot_map2`、`import einops`、`import flashinfer`、`torch.cuda.is_available()`、模型 `SHA256SUMS` 校验、挂载目录可写；输出 `ReadinessCheck.id`/`description`/`status`/`expected`/`actual`/`remediation`
- [x] T030 [US1] 实现 `prepare` 编排 `src/lingbot_env/pipeline.py` 并接入 `src/lingbot_env/cli.py`：身份 → 预检 → 缓存导入/获取 → 依赖 → 完整性 → 就绪，失败即终止并生成 `EnvManifest.failure`
- [x] T031 [US1] 生成首次运行的 manifest 与人类可读输出 `src/lingbot_env/manifest.py`、`src/lingbot_env/report.py`（`EnvManifest.result`、`EnvManifest.duration_seconds`）
- [x] T032 [US1] 运行 `tests/integration/test_prepare_first_run.py` 与 quickstart 场景 A，修复至通过

**Checkpoint**: US1 独立可用，即 MVP。

---

## Phase 4: User Story 2 - 重复执行不重复下载，失败可续传 (Priority: P2)

**Goal**: 幂等、可续传、断网可重复，且并发安全。

**Independent Test**: 在已就绪环境中断网重跑，确认零整包下载且通过；截断一个资产后重跑，确认只重取该项。

### Tests for User Story 2 ⚠️

- [x] T033 [P] [US2] 集成测试：二次运行识别全部已验证资产、不发起下载，`tests/integration/test_prepare_rerun.py`
- [x] T034 [P] [US2] 集成测试：`--offline` 通过；缺失资产时退出码 1 并在 `failure.remediation` 指出资产，`tests/integration/test_offline.py`
- [x] T035 [P] [US2] 单元测试：锁文件读写、`refresh-lock` 仅重算指定资产，`tests/unit/test_lock.py`

### Implementation for User Story 2

- [x] T036 [US2] 实现锁文件读写 `src/lingbot_env/integrity.py`：`LockFile.generated_at`、`LockFile.container.image_digest`、`LockFile.entries` 与 `LockedAsset.source_type`、`LockedAsset.resolved_revision`、`LockedAsset.tree_digest`、`LockedAsset.file_count`、`LockedAsset.total_bytes`、`LockedAsset.fetched_at`
- [x] T037 [US2] 实现幂等判定 `src/lingbot_env/pipeline.py`：逐资产比较 `LockedAsset.tree_digest` 与 `AssetEntry.source.revision`，已验证者跳过获取；仅对不一致项重新获取
- [x] T038 [US2] 实现 `refresh-lock` 子命令 `src/lingbot_env/integrity.py`、`src/lingbot_env/cli.py`：显式重算并写回锁文件；`prepare` 只新增/替换本次实际获取的条目，不改动已验证条目
- [x] T039 [US2] 实现 `--offline` 行为 `src/lingbot_env/fetch.py`、`src/lingbot_env/pipeline.py`：跳过所有网络动作，缺失或摘要不符时失败并列出待联网条目
- [x] T040 [US2] 实现续传与原子写入 `src/lingbot_env/fetch.py`：ModelScope 下载写入稳定 staging 目录以保留续传，成功后原子替换目标；完整性校验通过后才写入锁与 manifest；不完整资产视为未就绪并在下次重取
- [x] T041 [US2] 将并发保护接入 `prepare`/`refresh-lock` `src/lingbot_env/pipeline.py`：已有实例运行时立即失败并提示

**Checkpoint**: US1 与 US2 均独立通过。

---

## Phase 5: User Story 3 - 环境身份与资产来源可追溯 (Priority: P3)

**Goal**: 完整、可校验、可脱敏的环境清单与状态查询。

**Independent Test**: 读取 manifest 并与容器实际状态、资产版本逐项比对全部一致；替换资产后 `verify` 能发现并指出。

### Tests for User Story 3 ⚠️

- [x] T042 [P] [US3] 契约测试：manifest 通过 `src/lingbot_env/schemas/manifest.schema.json` 校验，`tests/contract/test_manifest_schema.py`
- [x] T043 [P] [US3] 集成测试：替换/损坏资产后 `verify` 失败并指明资产，`tests/integration/test_tamper_detection.py`
- [x] T044 [P] [US3] 单元测试：令牌、URL 凭据在 manifest、日志与 `--json` 输出中均被脱敏，`tests/unit/test_output_redaction.py`

### Implementation for User Story 3

- [x] T045 [US3] 补全 manifest `src/lingbot_env/manifest.py`：`EnvManifest.container`（含 `EnvManifest.container.image_digest`）、`EnvManifest.packages`、`EnvManifest.assets`、`EnvManifest.gpu`、`EnvManifest.checks`、`EnvManifest.duration_seconds` 全部必填字段
- [x] T046 [US3] 实现 `status` 子命令 `src/lingbot_env/status.py`：读取最近一次 manifest，输出摘要；无记录时退出码 1
- [x] T047 [US3] 在清单中记录资产许可证 `src/lingbot_env/manifest.py`：`EnvManifest.assets[].license` 记录 CC BY-NC 4.0 等许可标识，`docs/models.md` 说明 DINOv3/FAIR 非商用组件（FR-018）
- [x] T048 [US3] 在 `verify` 中实现替换检测 `src/lingbot_env/readiness.py`：资产树摘要与 `LockedAsset.tree_digest` 不一致时输出失败项与 `ReadinessCheck.remediation`
- [x] T049 [US3] 运行 `tests/contract/test_manifest_schema.py`、`tests/integration/test_tamper_detection.py` 与 quickstart 场景 C/E，修复至通过

**Checkpoint**: 三个故事独立可用，清单可审计。

---

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T050 [P] 完善 `README.md`：容器/镜像基线、依赖说明、一条命令快速开始、产物位置
- [x] T051 [P] 完善 `docs/models.md`：许可证与非商用提示、ModelScope 不可得例外登记模板
- [x] T052 [P] 补充边界用例 `tests/unit/test_edge_cases.py`：`exception_reason` 缺失、`revision` 为 `pending`、磁盘不足、并发锁冲突
- [x] T053 在容器内执行全量 `pytest tests/`，修复所有失败
- [x] T054 按 `quickstart.md` 场景 A–G 手动验证并记录结果
- [x] T055 对照章程五项原则做最终合规检查，并把结论写入 `README.md`（容器内执行、ModelScope 优先、可复现、测试先行、最小依赖、无密钥入库）

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖，可立即开始
- **Foundational (Phase 2)**: 依赖 Setup；**阻塞所有用户故事**
- **User Stories (Phase 3–5)**: 均依赖 Phase 2
  - US1 完成后 US2、US3 才能基于真实产物验证
  - US2 与 US3 可在 US1 完成后并行
- **Polish (Phase 6)**: 依赖全部目标故事完成

### User Story Dependencies

- **US1 (P1)**: 仅依赖 Foundational，无故事间依赖
- **US2 (P2)**: 依赖 US1 的获取与编排实现（T025–T030）
- **US3 (P3)**: 依赖 US1 的 manifest 骨架与 US2 的锁文件（T014、T036）

### Within Each User Story

- 测试先写并先失败，再实现
- 组件（identity/preflight/fetch/integrity）先于编排（pipeline）
- 编排先于 CLI 接入与端到端验证

### Parallel Opportunities

- Phase 1 中 T002–T008 可并行
- Phase 2 中 T010–T015、T017 可并行（不同文件）
- US1 中 T019–T021 测试可并行；T022–T029 中不同模块可并行
- US2 中 T033–T035 测试可并行
- US3 中 T042–T044 测试可并行

---

## Parallel Example: User Story 1

```bash
# 测试先行（三个文件互不冲突）
Task: "编写 tests/integration/test_prepare_first_run.py"
Task: "编写 tests/unit/test_identity.py"
Task: "编写 tests/unit/test_preflight.py"

# 组件实现（不同模块）
Task: "实现 src/lingbot_env/identity.py"
Task: "实现 src/lingbot_env/preflight.py"
Task: "实现 src/lingbot_env/packaging.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. 完成 Phase 1 Setup
2. 完成 Phase 2 Foundational（阻塞项）
3. 完成 Phase 3 US1
4. **停点验证**：执行 quickstart 场景 A，确认环境就绪
5. 可作为 MVP 交付

### Incremental Delivery

1. Setup + Foundational → 基础就绪
2. US1 → 首次准备可用（MVP）
3. US2 → 幂等、续传、离线
4. US3 → 清单审计与状态查询
5. 每个阶段独立验证后再进入下一阶段

---

## Notes

- [P] 表示不同文件且无未完成依赖
- 所有资产标识与 revision 已按 `spec.md` 澄清固定，不得改为分支名
- 依赖安装只补 `einops`、`flashinfer-python`，镜像已有版本不重装
- 本地模型缓存由宿主入口复制，容器不重启
- 已知风险：`flashinfer-python 0.7.6` 对 sm_120（RTX 5060）的内核支持未实测；若 `import flashinfer` 失败，按预检/就绪检查失败处理并在 `docs/models.md` 记录
- 提交按任务或逻辑组进行；任务完成后勾选复选框
- T054 实跑 quickstart A/B/C；D/E/G 由自动化测试覆盖；F 因模型公开、无需令牌而不适用

---
## Phase 7: Convergence
- [ ] T056 [CRITICAL] 补齐可由仓库文件重建等价环境的镜像定义（Dockerfile/compose 与锁定依赖），或在 `plan.md` 的 Complexity Tracking 中登记镜像不可重建的例外并取得维护者批准 per Constitution I (contradicts)
- [x] T057 [CRITICAL] 在环境 manifest 与 schema 中记录当前仓库 `git commit`、配置摘要与 `seed`（或显式说明不适用），并补充契约测试 per Constitution III (missing)
- [ ] T058 [CRITICAL] 将 `config/environment.yaml` 的 `container.workspace` 与 quickstart、实际仓库根统一为 `/home/dev/workspace/lingbot_demo`，并增加防回归测试 per plan: container.workspace (contradicts)
- [x] T059 [HIGH] 在 `run_readiness`（含 `verify --offline`）中加入挂载目录可写与数据资产可读检查，或让 `verify` 复用 preflight 的对应检查 per FR-013 (partial)
- [x] T060 [HIGH] 为 `lingbot-map-code` 在 `assets/inventory.yaml` 登记可验证的 checksum（或等价的 git tree 校验值），并在 inventory schema/loader 中强制 FR-003 的校验值字段 per FR-003 (partial)
- [ ] T061 [MEDIUM] 在 `run_preflight` 中显式检查 `git`、`modelscope` CLI 等外部工具存在，并给出可操作 remediation per FR-002 (partial)
- [ ] T062 [MEDIUM] GitHub tarball 获取路径增加提交内容验证（或改用可验证的 git clone），不得仅依赖自写的 source marker per FR-004 (partial)
- [ ] T063 [MEDIUM] 在 manifest 资产记录中显式列出 DINOv3、FAIR Noncommercial Research License 等非商用子许可，而不只记录 CC-BY-NC-4.0 per FR-018 (partial)
- [ ] T064 [MEDIUM] 修正 `README.md` 的 GPU 基线（RTX 3090 24 GB）使其与 plan、quickstart、manifest 的实际 RTX 5060 记录一致 per plan: GPU baseline (contradicts)
- [ ] T065 [MEDIUM] 在 `import_cache` 复制前后校验 SHA256SUMS，并改为 staging + 原子替换以支持中断续传，避免 `target.exists()` 跳过不完整副本 per FR-005 (partial)
- [ ] T066 [MEDIUM] 为 `requirements.lock` 增加哈希并让安装使用 `--require-hashes`（或修正 plan 中“带哈希”的决策），同时扩展 `parse_requirements` per plan: requirements.lock hashes (contradicts)
- [ ] T067 [MEDIUM] 让资源预检按 `assets/inventory.yaml` 的 `size_hint_gb` 与 `min_gpu_memory_mb` 汇总核算磁盘/显存需求 per plan: preflight asset accounting (partial)
- [ ] T068 [MEDIUM] 将 ModelScope staging 目录按 revision 隔离或在 revision 变化时清空，并拒绝目标中的多余旧文件，防止版本混用 per FR-009 (partial)
- [ ] T069 [LOW] 统一 quickstart 的启动方式：容器内直接执行 `bootstrap.sh` 会跳过宿主侧缓存导入；补充说明或让容器内入口也能完成缓存导入 per T024 (partial)
- [ ] T070 [LOW] 审查并登记 `bootstrap.sh` 中未在 spec/plan 出现的 `FLASHINFER_WORKSPACE_BASE` 与仓库内 `.cache` 行为，说明必要性或移除 per Constitution V (unrequested)

---
## Phase 8: Convergence
- [ ] T071 [CRITICAL] 在 `docker/docker-compose.yml` 与 `docker/.env` 中以 digest 固定镜像引用，并补齐 Dockerfile/build 定义或登记经批准的例外，使镜像可仅凭仓库文件重建 per Constitution I (contradicts)
- [ ] T072 [MEDIUM] 移除 `docker/docker-compose.yml` 对宿主 `~/.cache/modelscope` 的直接挂载，或同步更新 spec/plan、`import_cache` 与 manifest 假设，消除“缓存容器内不可见、必须复制到 `models/`”的冲突 per spec: model cache assumption (contradicts)
- [ ] T073 [MEDIUM] 审查并登记 compose 中未在 spec/plan 出现的 `privileged`、`network_mode: host`、`docker.sock`、`/etc/shadow`、`/etc/ssh`、`restart: always` 等设置，删除不必要项或说明理由，并把 determinism 注释的“宪法 V”改为宪法 III per Constitution V (unrequested)
