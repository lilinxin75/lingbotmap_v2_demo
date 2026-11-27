# Quickstart: 基础环境准备

本指南用于在目标容器中端到端验证本功能。实现细节与任务拆分见 `tasks.md`；字段定义见
[data-model.md](./data-model.md)，命令契约见 [contracts/cli.md](./contracts/cli.md)。

## 前置条件

| 项 | 要求 | 检查方式 |
|---|---|---|
| 容器 | `cuda12_8_torch_2_9_1_core_dev` 正在运行 | `docker ps` |
| 镜像 | `registry.gitlab.ultirobotics.com/docker/ros2/2.9.1_cuda12.8_cudnn9:260209` | `docker inspect ... --format '{{.Config.Image}}'` |
| 挂载 | 宿主 `~/workspace` → 容器 `/home/dev/workspace` | `docker exec ... ls /home/dev/workspace/lingbot_demo` |
| GPU | 容器内可见 RTX 5060、驱动 580.x | `docker exec ... nvidia-smi` |
| 磁盘 | 项目所在文件系统可用空间 ≥ 模型总量 + 20% | `df -h` |
| 本地模型缓存（可选） | 宿主机 `~/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2`（存在则由入口复制到 `models/`，不存在则容器内下载） | `sha256sum -c SHA256SUMS` |
| 网络（首次） | 可达 ModelScope 与内部 Git 源 | 由预检自动判断 |
| 凭证（如需要） | `MODELSCOPE_API_TOKEN`；内部 Git 用已挂载 `~/.ssh` | 由预检提示缺失项 |

## 场景 A：首次准备（SC-001、SC-002、SC-006）

```bash
docker exec cuda12_8_torch_2_9_1_core_dev bash -lc \
  'cd /home/dev/workspace/lingbot_demo && ./scripts/bootstrap.sh'
```

**预期**：
- 六个阶段依次输出（身份核验、资源预检、资产获取、依赖校验、完整性、就绪检查）；
- 退出码 `0`，末行 `结果: SUCCESS` 并给出 manifest 路径；
- `results/environment/<run-id>/manifest.json` 通过 `contracts/manifest.schema.json` 校验；
- 清单中 100% 资产为 `verified`，`inventory.lock.json` 已生成。

> 若清单中仍有 `revision: pending`，命令会在获取前失败并列出待填条目——这是预期行为，
> 先补齐 `assets/inventory.yaml`。

## 场景 B：幂等重跑（SC-003、SC-004）

在场景 A 成功后立刻再次执行同一命令。

**预期**：
- 不发起任何资产整包下载（可从日志确认无 `download` 动作）；
- 耗时不超过首次的 10% 或 1 分钟（取较大者）；
- 退出码 `0`，生成新的 `run-id` 目录。

## 场景 C：断网重复（SC-003）

```bash
docker exec cuda12_8_torch_2_9_1_core_dev bash -lc \
  'cd /home/dev/workspace/lingbot_demo && ./scripts/bootstrap.sh verify --offline'
```

**预期**：所有本地校验与就绪检查通过，退出码 `0`，无网络错误。
若人为删除一个模型目录后执行，预期退出码 `1`，`failure.remediation` 指向缺失资产。

## 场景 D：身份不符（SC-005）

把 `config/environment.yaml` 的 `container.name` 临时改为 `wrong-name` 后执行场景 A。

**预期**：在任何下载前失败；输出显示期望值与实际值；退出码 `1`。

## 场景 E：资产损坏（SC-007）

对某个已就绪资产追加一个字节或删除一个文件，然后执行场景 A。

**预期**：仅该资产被重新获取或校验失败；manifest 指出资产 id 与摘要差异；其余资产不重下。

## 场景 F：凭据缺失

取消设置 `MODELSCOPE_API_TOKEN`（若某资产需要），执行场景 A。

**预期**：失败信息给出环境变量名与获取方式，且输出中不出现任何令牌片段。

## 场景 G：并发保护

同时启动两个 `prepare`。

**预期**：第二个立即以退出码 `1` 失败，提示已有实例在运行；不产生交叉写入。

## 验收对照

| 规格项 | 验证场景 |
|---|---|
| SC-001 零手工完成 | A |
| SC-002 100% 资产校验一致 | A |
| SC-003 断网通过且零下载 | B、C |
| SC-004 重跑耗时 | B |
| SC-005 故障可诊断 | D、F |
| SC-006 manifest 完整 | A（schema 校验） |
| SC-007 损坏可发现 | E |
