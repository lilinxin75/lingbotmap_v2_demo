# Phase 0 Research: 基础环境准备

所有结论基于 2026-11-27 对目标容器的实测（Python 3.11.14 / torch 2.9.1+cu128 /
ModelScope 1.34.0 / RTX 5060 8 GB / 603 GB 可用）与项目章程。

## 1. 执行模型：薄宿主入口 + 容器内 Python

- **Decision**: 唯一入口 `scripts/bootstrap.sh` 在宿主机运行，仅执行 `docker inspect`
  与 `docker exec`；其余逻辑全部由容器内 `python3 -m lingbot_env` 执行。
- **Rationale**: 章程要求所有工作在容器内完成，宿主机不得安装项目依赖；宿主机只需
  `docker` CLI，脚本不解析业务配置（配置全部在容器内读取），避免两处事实来源。
- **Alternatives considered**:
  - 纯容器内脚本：无法在下载前核验容器名与镜像，FR-001 难以满足。
  - 宿主机 Python 实现：会引入宿主机依赖，违反原则 I。

## 2. 容器身份核验

- **Decision**: 在容器内通过已挂载的 `/var/run/docker.sock` 执行
  `docker inspect $HOSTNAME`，比对 `Config.Image`（规范化后）与 `Name`；镜像 digest 用
  `docker image inspect` 记录。socket 不可用时**失败关闭**，并给出修复提示。
- **Rationale**: 容器内无法直接读取自身镜像名；socket 已实测挂载且 `docker` CLI 可用。
  失败关闭保证"身份未证实即不下载"。
- **Alternatives considered**:
  - 仅凭 `$HOSTNAME` 或 `/.dockerenv`：无法证明镜像，过弱。
  - 依赖入口传入期望值：属自述而非核验，违反 FR-001 的精神。

## 3. 资产获取：ModelScope CLI 优先

- **Decision**: 模型与数据集统一调用 `modelscope download`
  （`--model`/`--dataset`、`--revision`、`--local_dir`）；代码用 `git clone` +
  `git fetch <commit>` 后 `checkout --detach`，校验 `rev-parse HEAD`。
- **Rationale**: 容器自带 ModelScope 1.34.0，CLI 已实测支持上述参数；固定 revision 满足
  章程；不引入额外下载工具。
- **Alternatives considered**:
  - `modelscope` SDK 的 `snapshot_download`：能力等价，但脚本内 CLI 更易重跑与排错。
  - `huggingface_hub`：容器未安装，且违反 ModelScope 优先。

## 4. 幂等与续传

- **Decision**: 每次运行先对目标目录做摘要并与锁文件比对；已通过者跳过。未通过者重新
  执行同一获取命令（ModelScope CLI 自带断点能力作为第一道，完整性校验作为最终判定）。
  ModelScope 下载写入稳定的 staging 目录以保留续传能力，成功后原子替换目标目录。
- **Rationale**: 以"校验通过"而非"文件存在"作为完成标志，避免半截文件被误用；
  重试沿用同一命令，无需自研协议。
- **Alternatives considered**: 自行分片下载：复杂度和维护成本明显高于收益。

## 5. 完整性：目录树摘要 + 锁定文件

- **Decision**: 对每个资产目录计算树摘要：按相对路径排序，对 `sha256(path)+sha256(file)`
  再做 SHA-256；结果写入 `assets/inventory.lock.json` 并提交。清单条目可声明上游校验值，
  存在时优先与上游比对。
- **Rationale**: ModelScope 暂不提供稳定的整包校验值；树摘要可检测替换、截断与缺文件，
  锁定文件使首次获取结果可复现、可审查。
- **Alternatives considered**:
  - 仅记录 revision：无法发现本地损坏。
  - 单文件哈希：模型目录含多文件，无法覆盖结构。
- **Rule**: 已通过校验的条目只能由显式 `refresh-lock` 手工重算；`prepare` 可新增条目，
  或替换本次实际重新获取资产的条目，但不改动已验证条目。

## 6. 清单格式

- **Decision**: 人读清单用 YAML（`assets/inventory.yaml`），机器锁与清单用 JSON；
  二者均按 `contracts/` 中的 JSON Schema 校验。
- **Rationale**: 容器自带 PyYAML 与 jsonschema；YAML 便于人工登记 revision 与许可证，
  JSON 适合程序读写与 diff。
- **Alternatives considered**: 单一 JSON：可读性差；TOML：需额外依赖。

## 7. 依赖策略：已有版本优先，只补缺失核心依赖

- **Decision**: `config/environment.yaml` 声明镜像必须提供的包及最低版本（torch、
  modelscope、yaml、pytest、jsonschema）；不满足即失败并提示重建镜像。镜像已提供的包
  一律不重装、不升级。仅 `einops` 与 `flashinfer-python` 两个缺失的核心依赖通过
  `.venv --system-site-packages` + `requirements.lock` 安装（`pip install --require-hashes`）。
  `benchmark` 与 `vis` 可选依赖不在本次范围。
- **Rationale**: 镜像已由 digest 固定，覆盖 torch 等大包，重装既慢又可能引入不可控升级；
  只补缺失项满足"环境就绪"且符合最小依赖原则（章程 V）。
- **Alternatives considered**:
  - 每次 `pip install -U`：破坏可复现性，明确拒绝。
  - 安装全部 `[benchmark]`/`[vis]`：体积大、编译风险高，当前无使用方，YAGNI。

## 8. 离线行为

- **Decision**: 默认在线；`--offline` 或检测到断网时，跳过所有网络获取，只做本地校验与
  就绪检查。资产缺失或摘要不符在离线模式下报错并列出需要联网补齐的条目。
- **Rationale**: 满足章程"缓存就绪后离线可重复"；显式开关避免误判网络抖动为离线。
- **Alternatives considered**: 自动重试直至超时：慢且掩盖问题。

## 9. 凭证

- **Decision**: ModelScope 令牌经 `MODELSCOPE_API_TOKEN` 环境变量注入（不通过命令行参数，
  避免出现在进程列表）；内部 Git 使用容器内已挂载的 `~/.ssh` 或 `GIT_ASKPASS`。日志与
  manifest 做脱敏，任何匹配令牌形态的字符串不得输出。
- **Rationale**: 满足 FR-015；容器已挂载 `/home/dev/.ssh`（实测），SSH 方式最简单。
- **Alternatives considered**: 写入配置文件：有泄露风险，拒绝。

## 10. 失败诊断与退出码

- **Decision**: 退出码 `0` 成功、`1` 任意失败、`2` 用法错误；失败报告固定四段：
  步骤、期望、实际、下一步。`--json` 时输出结构化失败对象。
- **Rationale**: FR-014 要求可操作信息与确定性非零状态；固定结构便于测试断言。
- **Alternatives considered**: 细分错误码：当前无消费方，属过度设计（原则 V）。

## 11. 并发保护

- **Decision**: 对 `results/environment/.bootstrap.lock` 使用 `flock` 非阻塞加锁；
  已有实例运行时立即失败并提示。
- **Rationale**: 两个并发准备会同时写同一目录，破坏摘要与 manifest。
- **Alternatives considered**: 依赖用户自律：不可测试，不采用。

## 12. Git LFS 缺失

- **Decision**: 获取后扫描 LFS 指针文件（内容以 `version https://git-lfs.github.com/spec/`
  开头），发现即失败并提示在容器内安装 `git-lfs` 或改用 ModelScope 发布物。
- **Rationale**: 容器实测无 `git-lfs`；指针文件会被静默当作源码，导致后续难以排查的失败。
- **Alternatives considered**: 自动 `apt install git-lfs`：修改容器系统组件，违反章程边界。

## 13. 测试策略

- **Decision**: 单元测试覆盖清单 schema、路径解析、树摘要、身份与预检判定、脱敏；
  集成测试用本地临时目录伪造资产源（`file://` 与假的 modelscope 命令 shim），覆盖：
  首跑成功、二次运行零下载、断网通过、摘要不符只重取一项、身份不符提前失败。
- **Rationale**: 真实模型下载不适合作为 CI 门禁；用 shim 保证流程可测且快，另设手动冒烟。
- **Alternatives considered**: 只做真实端到端测试：慢、依赖网络、无法覆盖故障分支。

## 14. 资产具体标识（已登记）

- **Decision**: 代码 `https://github.com/Robbyant/lingbot-map-v2` @
  `078b54485830c74ab1d3797667073e3e8353f3b9`；模型 ModelScope
  `Robbyant/lingbot-map-v2` @ `984dcffb664bcd6deabb61645ab9cbb4b0ef7b8d`
  （10 个文件，4.63 GB；`model_weights.pt` 的 SHA-256 见上游 `SHA256SUMS`）；本次不涉及数据集。
  标识只存在于 `assets/inventory.yaml`，不写死在代码中。
- **Rationale**: 均为不可变提交号；ModelScope 的 `revision` 参数可解析提交哈希（实测返回 200）。
- **Alternatives considered**: 使用 `main`/`master` 分支名：可漂移，违反 FR-017。

## 15. 本地模型缓存导入

- **Decision**: 宿主机 `~/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2`（4.4 GB，
  `sha256sum -c SHA256SUMS` 实测通过）由 `scripts/bootstrap.sh` 在 `docker exec` 前检查；
  若目标目录缺失则先做磁盘预检，再 `cp -a` 到项目挂载目录 `models/Robbyant/lingbot-map-v2/`。
  缓存不存在时退回容器内 ModelScope 下载。复制完成后统一按 `SHA256SUMS` 复核。
- **Rationale**: 该路径未挂载进容器；复制避免重启容器，模型落在规划的宿主机挂载目录，
  满足 FR-005 与澄清结论。
- **Alternatives considered**: 重启容器增加挂载（中断开发环境、依赖原启动参数）；
  硬链接（共享 inode，语义隐晦）；容器内重复下载（浪费 4.4 GB 流量）。
