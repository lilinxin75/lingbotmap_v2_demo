<!--
Sync Impact Report
==================
- Version change: (未批准) → 1.0.0
- Modified principles: 无（首次批准，模板占位符全部替换）
- Added principles:
    - I. 容器内执行（NON-NEGOTIABLE）
    - II. ModelScope 优先的模型与数据集获取（NON-NEGOTIABLE）
    - III. 可复现与可追溯
    - IV. 测试先行与基线度量
    - V. 简洁与最小依赖（YAGNI）
- Added sections:
    - 技术约束（Technology & Environment Constraints）
    - 开发工作流与质量门禁（Development Workflow & Quality Gates）
    - Governance › 修订记录
- Removed sections: 无
- Deferred TODOs: 无
-->

# LingBot Map V2 测试项目章程

## Core Principles

### I. 容器内执行（Container-Only Execution，NON-NEGOTIABLE）

所有测试 MUST 在容器内运行：镜像构建、单元测试、集成测试、基准评估、数据预处理与指标计算。
宿主机 MUST NOT 为运行本项目测试安装项目依赖；宿主机只承担编排职责（容器运行时、挂载卷、查看产物）。

- 镜像 MUST 能仅凭仓库内文件（Dockerfile、compose 文件、锁定依赖）重建出等价环境，
  禁止依赖只存在于某台机器上的隐式环境。
- 需要宿主机配合的前置条件（GPU 驱动、GPU 容器支持、模型缓存盘）MUST 在文档中声明，
  并由启动脚本或预检脚本自动校验，失败时给出可操作的错误信息。
- 例外（如必须使用宿主机调试工具）MUST 在 plan.md 中说明理由，且不得成为测试通过与否的依赖。

**Rationale**: 容器是"测试稳定"的物质基础。它把环境差异收敛到镜像里，
让本地、CI 与同事机器得到同样的结果，也避免污染宿主机。

### II. ModelScope 优先的模型与数据集获取（ModelScope-First Assets，NON-NEGOTIABLE）

凡能在 ModelScope 获取的模型权重、checkpoint 与数据集，MUST 通过 ModelScope 获取
（modelscope CLI 或 SDK），并固定 revision；MUST NOT 使用 GitHub / Hugging Face 等
来源的同一资产。

- 模型权重 MUST NOT 写入镜像层；权重 MUST 存放在宿主机挂载的模型缓存目录
  （默认 `models/`，或 `MODELSCOPE_CACHE` 指定的目录），该目录 MUST 加入 `.gitignore`。
- 仅当资产在 ModelScope 上确实不存在时，方可使用其它来源；此时 MUST 在仓库文档
  （如 `docs/models.md`）记录：资产名、ModelScope 不可得的原因、替代来源、revision 与校验值。
- 每个被使用的模型 MUST 在模型清单中登记：ModelScope ID、revision、用途、许可证。
- 访问令牌等凭证 MUST 通过环境变量注入，MUST NOT 提交到仓库、写入镜像或打入日志。
- 在缓存已就绪的前提下，完整测试 MUST 可在断网环境运行；联网只用于拉取镜像与模型。

**Rationale**: 统一来源降低网络与可达性风险，固定 revision 保证同一测试在不同时间可复现，
缓存外置让镜像保持小且稳定。这是项目"简洁稳定"的核心约束。

### III. 可复现与可追溯（Reproducibility & Traceability）

- 基础镜像 MUST 以确切 tag 加 digest 引用；依赖 MUST 由锁定文件固定版本。
- 模型与数据集 MUST 固定 revision；测试配置 MUST 纳入版本控制。
- 任何随机过程（采样、增强、初始化）MUST 接受固定 seed。
- 每次运行 MUST 产出机器可读的运行清单（run manifest），至少包含：镜像 digest、git commit、
  模型与数据集 revision、配置摘要、seed、时间戳、GPU 型号与驱动版本。
- 在缓存就绪、镜像相同的条件下重复运行，MUST 得到相同指标；若存在固有非确定性，
  MUST 在文档中给出可接受的误差范围。

**Rationale**: 无法复现的测试结果等于没有结果。运行清单让任意一次结论都能被追溯与重跑。

### IV. 测试先行与基线度量（Test-First & Baseline Metrics）

- 每个测试用例 MUST 先定义通过标准（指标、阈值、允许误差），再实现或接入。
- 数据解析、模型适配、指标计算 MUST 有单元测试；端到端流程 MUST 有基于小样本
  黄金数据集的集成测试与冒烟测试。
- 每次评估 MUST 与已记录的基线对比；关键指标回退超出阈值 MUST 视为失败，
  并在报告中显式标注。
- 结果 MUST 写入挂载的结果目录（如 `results/`），每次运行一个独立子目录，
  且提供机器可读格式（JSON/CSV）以便比较。

**Rationale**: 本项目的目的就是测试，判定标准必须可执行、可比较，而不是凭肉眼观察输出。

### V. 简洁与最小依赖（Simplicity，YAGNI）

- 项目 MUST 保持单一用途与最小结构：一个容器编排入口、一种配置文件格式、一份依赖清单。
- 新增依赖 MUST 在变更说明中给出理由；能用标准库或已有依赖完成的，MUST NOT 引入新依赖。
- MUST NOT 复制上游模型代码；优先使用上游发布包或 ModelScope 发布的资产。
- 每个脚本 MUST 有明确且不重叠的职责，禁止多套并行的等价入口。
- 任何新增复杂度 MUST 在 plan.md 的 Complexity Tracking（或等价章节）中证明必要，否则删除。

**Rationale**: 测试工程的可靠性来自可理解、可维护的体积。每多一个依赖或入口，
就多一处可能悄悄改变结果的地方。

## 技术约束（Technology & Environment Constraints）

- 容器运行时：OCI 兼容（Docker 或 Podman）；最终选型、基础镜像与 Python 版本 MUST 在
  plan.md 中固定并写入 README。
- 模型缓存：默认仓库内 `models/` 目录，可被 `MODELSCOPE_CACHE` 覆盖；目录 MUST 被忽略提交。
- 结果目录：运行产物写入 `results/`（或 plan.md 中声明的等价目录），MUST 被忽略提交。
- 网络：镜像拉取与模型下载之后，测试流程 MUST 支持离线重复运行。
- 仓库、镜像、日志与结果文件 MUST NOT 出现明文令牌或私钥。
- 宿主机资源（GPU 显存、磁盘）由预检脚本校验，不满足时 MUST 在启动阶段失败并说明原因。

## 开发工作流与质量门禁（Development Workflow & Quality Gates）

- 所有需求经 Spec Kit 流程推进：`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-implement`；plan.md MUST 说明如何在容器内复现与验证本次改动。
- 合入前每项变更 MUST 通过以下门禁：
  1. 容器可重建：从干净状态构建镜像成功。
  2. 冒烟测试：容器内黄金样本端到端通过。
  3. 资产合规：模型清单完整，新增资产符合原则 II。
  4. 凭证扫描：无令牌、私钥或敏感路径提交。
  5. 结果可比：提供新基线，或说明基线为何不变。
- 代码评审 MUST 逐条核对本章程；违反非协商原则的变更不得合入，除非按 Governance 取得例外。
- README MUST 提供一条命令跑通冒烟测试的快速开始；`docs/models.md` MUST 维护模型来源清单。

## Governance

本章程优先于其它工程实践；任何流程文档、脚本或约定与本章程冲突时，以本章程为准。

- **修订程序**：提出变更 → 说明动机与影响面 → 更新本章程正文与修订记录 → 同步更新
  Sync Impact Report 与版本号 → 经项目维护者批准后生效。只记录在对话或代码注释中的
  规则不构成章程。
- **版本策略**（语义化）：MAJOR 为删除或重定义不兼容的治理条款、非协商原则；
  MINOR 为新增原则或对现有条款的实质性扩展；PATCH 为澄清、措辞与错别字修正。
- **合规审查**：每次 spec、plan、tasks、实现与评审 MUST 对照本章程逐条检查；
  例外 MUST 在 plan.md 的 Complexity Tracking（或等价章节）中记录理由与影响，
  并获得维护者批准。
- **运行时指引**：日常开发约定见 CLAUDE.md 与 `docs/`，但不得与本章程冲突。

### 修订记录

| 版本 | 日期 | 变更 |
|------|------|------|
| 1.0.0 | 2026-11-27 | 首次批准：确立容器内执行、ModelScope 优先、可复现、测试先行、简洁五项原则 |

**Version**: 1.0.0 | **Ratified**: 2026-11-27 | **Last Amended**: 2026-11-27
