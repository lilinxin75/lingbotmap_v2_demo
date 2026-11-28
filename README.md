# LingBot Map V2 测试环境

本仓库为 LingBot Map V2 提供可复现的测试环境准备流程：拉取代码、复用已下载的模型、
补齐缺失依赖，并通过就绪检查证明环境可用。所有实际工作在指定容器内执行。

## 环境基线

| 项 | 值 |
|---|---|
| 容器 | `cuda12_8_torch_2_9_1_core_dev` |
| 镜像 | `registry.gitlab.ultirobotics.com/docker/ros2/2.9.1_cuda12.8_cudnn9:260209` |
| 镜像 digest | `sha256:5b06378be6c002cec88aceaf6b5eabb3f9f06770bc35367381ae9e6cdecb1a1a`（身份核验强制比对） |
| Python | 3.11（镜像自带 `/opt/conda`） |
| PyTorch | 2.9.1+cu128（镜像自带，不重装） |
| ModelScope | 1.34.0（镜像自带） |
| GPU | 需 BF16 支持的 CUDA GPU（当前 RTX 3090 24 GB） |
| 工作区挂载 | 宿主 `~/workspace` ↔ 容器 `/home/dev/workspace` |

## 快速开始

在宿主机执行唯一入口：

```bash
./scripts/bootstrap.sh prepare
```

流程：容器身份核验 → 资源预检 → 代码/模型获取 → 依赖补装 → 完整性校验 → 就绪检查，
最终输出 `results/environment/<run-id>/manifest.json`。

常用命令：

```bash
./scripts/bootstrap.sh verify --offline   # 断网复检
./scripts/bootstrap.sh status             # 查看最近一次清单
./scripts/bootstrap.sh refresh-lock       # 显式重算资产锁
```

## 资产来源

| 资产 | 来源 | 固定版本 |
|---|---|---|
| 推理代码 | https://github.com/Robbyant/lingbot-map-v2 | `078b54485830c74ab1d3797667073e3e8353f3b9` |
| 模型 | ModelScope `Robbyant/lingbot-map-v2` | `984dcffb664bcd6deabb61645ab9cbb4b0ef7b8d` |

模型缓存位于宿主机 `~/.cache/modelscope/`（兼容旧版 `hub/models/Robbyant/lingbot-map-v2`
与新版 `models/Robbyant--lingbot-map-v2/snapshots/master` 两种布局）；
入口脚本在目标缺失时自动复制到 `models/Robbyant/lingbot-map-v2/`，不重启容器。
许可证与合规提示见 [`docs/models.md`](docs/models.md)。

## 产物与忽略项

| 路径 | 内容 | 是否入库 |
|---|---|---|
| `config/environment.yaml` | 容器、路径、依赖基线 | 是 |
| `assets/inventory.yaml` | 声明式资产清单 | 是 |
| `assets/inventory.lock.json` | 解析版本与目录摘要（首次 prepare 生成） | 是 |
| `models/`、`third_party/`、`data/` | 资产 | 否 |
| `results/` | 运行清单与日志 | 否 |
| `.venv/` | 缺失依赖隔离环境 | 否 |

## 约束

- 容器内执行：宿主机只负责 `docker inspect/exec` 与缓存复制。
- ModelScope 优先：模型与数据来自 ModelScope；例外登记见 `docs/models.md`。
- 已有版本优先：镜像自带的 torch/numpy/opencv/Pillow 不重装、不升级。
- 只补缺失依赖：`einops`、`flashinfer-python`、`pytest`（仅测试用）安装到 `.venv`
  （`--system-site-packages`）。
- 不可变版本：代码与模型均使用提交号，不使用分支名。
- 资产校验：清单每项登记 `checksum`；代码按目录树 SHA-256 校验，模型按上游
  `SHA256SUMS` 校验。
- 就绪检查：`verify` 覆盖依赖导入、GPU、资产校验、挂载目录可写与数据资产可读。
- 可追溯：环境清单记录镜像 digest、仓库 commit、配置摘要、资产 revision、依赖版本与 GPU 信息；
  环境准备无随机过程，`seed` 显式记录为 `null`。

## 已知风险

`flashinfer-python 0.7.6` 已在 RTX 5060（sm_120）上通过导入检查；实际推理内核尚未在
本功能中执行。首次推理时若出现内核编译或架构相关错误，请保留失败清单并核对 FlashInfer
与 CUDA 12.8 的兼容版本。
