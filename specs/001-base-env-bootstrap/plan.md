# Implementation Plan: 基础环境准备

**Branch**: `001-base-env-bootstrap` | **Date**: 2026-11-27 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-base-env-bootstrap/spec.md`

## Summary

为 LingBot Map V2 测试提供一套可复现的环境准备流程：在指定容器
`cuda12_8_torch_2_9_1_core_dev`（镜像
`registry.gitlab.ultirobotics.com/docker/ros2/2.9.1_cuda12.8_cudnn9:260209`）内，
由唯一入口 `scripts/bootstrap.sh` 完成容器身份核验、资源预检、按声明式清单获取
代码/模型/数据、校验完整性、安装锁定依赖、执行就绪检查，并产出机器可读的环境清单。
流程幂等、可续传、缓存就绪后完全离线可重复。

技术要点：宿主机的 bash 入口只用 `docker` 做编排；所有实际工作通过 `docker exec`
在容器内由 Python 3.11（镜像自带）执行；模型与数据集一律经 ModelScope 获取并固定
revision；完整性用目录树摘要 + 锁定文件保证；不引入新的宿主机依赖，镜像自带依赖只校验
不重装，仅补缺失的 `einops`、`flashinfer-python`。

## Technical Context

**Language/Version**: Python 3.11.14（容器 `/opt/conda`，镜像自带）；Bash 5.x（入口脚本）

**Primary Dependencies**: ModelScope CLI/SDK 1.34.0、PyTorch 2.9.1+cu128、PyYAML、pytest
（镜像自带，只校验不重装）；缺失的 `einops`、`flashinfer-python` 经 `.venv`
（`--system-site-packages`）按锁文件安装，不安装 `benchmark`/`vis` 可选依赖

**Storage**: 文件系统。模型 `models/`、代码 `third_party/`、数据 `data/`、运行清单
`results/environment/<run-id>/`、锁定 `assets/inventory.lock.json`（均除锁定文件外不入库）

**Testing**: pytest（容器内），单元测试覆盖清单解析、摘要计算、身份/预检判定；
集成测试以 dry-run + 本地伪造资产覆盖完整流程，再对一个真实缓存资产做冒烟

**Target Platform**: Linux 容器 `cuda12_8_torch_2_9_1_core_dev`，镜像 digest
`sha256:5b06378be6c002cec88aceaf6b5eabb3f9f06770bc35367381ae9e6cdecb1a1a`；
GPU NVIDIA RTX 5060（8151 MiB，驱动 580.119.02）；磁盘可用约 603 GB

**Project Type**: 单项目 CLI/工具（single project）

**Performance Goals**: 已就绪状态下重复准备 ≤ 1 分钟；就绪检查 ≤ 2 分钟；
首次准备在 100 Mbps 网络下 ≤ 30 分钟（模型下载量另计）

**Constraints**: 缓存就绪后必须断网可重复；宿主机不得安装项目依赖；容器身份不匹配时
在下载前失败；GPU 显存 8 GB 对模型体量构成约束，需在资产清单登记体积并在预检中核算

**Scale/Scope**: 1 个上游代码仓库（GitHub `Robbyant/lingbot-map-v2` @ `078b5448…`）+
1 个模型资产（ModelScope `Robbyant/lingbot-map-v2` @ `984dcffb…`，约 4.4 GB）+ 0 个数据集；
单容器、单用户、顺序执行

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原则 | 门禁 | 本方案 | 结论 |
|---|---|---|---|
| I. 容器内执行（NON-NEGOTIABLE） | 所有实际工作在容器内；宿主机只编排 | 入口仅调用 `docker inspect/exec`；Python 逻辑全部在容器内运行 | PASS |
| II. ModelScope 优先（NON-NEGOTIABLE） | 模型/数据经 ModelScope 并固定 revision；权重不入镜像；例外需登记 | 获取层对 `kind=model/dataset` 强制 `source.type=modelscope`；`docs/models.md` 承载例外；`models/` 挂载于宿主机工作区 | PASS |
| III. 可复现与可追溯 | 镜像 tag+digest、依赖锁定、资产 revision、manifest | 身份核验记录 tag+digest；`inventory.lock.json` 固定解析结果与树摘要；manifest 覆盖全部必填字段 | PASS |
| IV. 测试先行与基线度量 | 先定通过标准；有单元与集成测试 | 每个动作先写 pytest 用例；集成测试覆盖首跑、重跑、断网、故障注入 | PASS |
| V. 简洁与最小依赖（YAGNI） | 单一入口、一种配置格式、最小依赖 | 一个 `bootstrap.sh` 入口；YAML 清单 + JSON 锁/清单；不新增宿主机依赖，镜像依赖只校验 | PASS |

无违规，复杂度追踪表留空。

## Project Structure

### Documentation (this feature)

```text
specs/001-base-env-bootstrap/
├── plan.md              # 本文件
├── research.md          # Phase 0 输出
├── data-model.md        # Phase 1 输出
├── quickstart.md        # Phase 1 输出
├── contracts/           # Phase 1 输出（CLI 与文件契约）
└── tasks.md             # Phase 2 输出（/speckit-tasks 生成）
```

### Source Code (repository root)

```text
lingbot_demo/
├── scripts/
│   └── bootstrap.sh              # 唯一人工入口（宿主机执行，docker exec 进容器）
├── src/lingbot_env/
│   ├── __init__.py
│   ├── __main__.py               # python -m lingbot_env
│   ├── cli.py                    # prepare / verify / status 子命令
│   ├── config.py                 # 读取 config/environment.yaml
│   ├── identity.py               # 容器名/镜像 tag/digest 核验（docker socket）
│   ├── preflight.py              # GPU、磁盘、挂载、工具、网络可达性
│   ├── inventory.py              # 清单加载与 schema 校验
│   ├── fetch.py                  # git 与 ModelScope 获取（幂等、续传）
│   ├── integrity.py              # 目录树摘要、锁文件读写、校验
│   ├── packaging.py              # 锁定依赖与 .venv 管理
│   ├── manifest.py               # 环境清单生成
│   ├── readiness.py              # 就绪检查项
│   └── report.py                 # 人类可读 + JSON 双输出
├── config/
│   └── environment.yaml          # 容器名、镜像引用、路径、期望包版本
├── assets/
│   ├── inventory.yaml            # 声明式资产清单（revision 必须固定）
│   └── inventory.lock.json       # 生成并提交的解析结果与摘要
├── docs/
│   └── models.md                 # 模型来源、许可证、ModelScope 例外登记
├── requirements.lock             # 项目额外依赖（带哈希；初始为空）
├── tests/
│   ├── unit/                     # 清单、摘要、判定逻辑
│   └── integration/              # 首跑/重跑/断网/故障注入
├── third_party/                  # 上游代码（不入库）
├── models/                       # 模型与缓存（不入库）
├── data/                         # 数据集（不入库）
├── results/                      # 运行清单与日志（不入库）
├── .gitignore
└── README.md
```

**Structure Decision**: 单项目 CLI 结构。代码分为"薄入口（bash）+ 纯 Python 包"，
使宿主机只需 `docker`，而全部逻辑与测试都在容器内，符合原则 I 与 V。

## Phase 0: Research

研究结论见 [research.md](./research.md)，涵盖：执行模型、ModelScope 获取与续传、
完整性摘要与锁定、依赖策略、身份核验、离线行为、凭证处理、失败诊断与并发保护。

## Phase 1: Design

- 数据模型：[data-model.md](./data-model.md)
- 契约：[contracts/cli.md](./contracts/cli.md)、[contracts/inventory.schema.json](./contracts/inventory.schema.json)、[contracts/manifest.schema.json](./contracts/manifest.schema.json)
- 验证指南：[quickstart.md](./quickstart.md)

**Post-design Constitution Check**: 设计未引入新的违规项。清单 YAML 与锁 JSON 的分离
保护"声明版本"不被自动覆盖；`refresh-lock` 作为显式人工动作，保证 digest 可审查。
就绪检查读取 manifest 与锁文件，不接触上游代码内部结构，维持容器内单一入口与最小依赖。

## Complexity Tracking

> 无 Constitution Check 违规项，本节留空。
