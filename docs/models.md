# 模型与代码来源清单

本文件是 `assets/inventory.yaml` 的人类可读说明，并登记 ModelScope 不可得时的例外。
修改资产版本时，请同时更新清单与锁定文件（`assets/inventory.lock.json`）。

## 代码

| 名称 | 来源 | 固定版本 | 许可证 |
|---|---|---|---|
| LingBot Map V2 inference code | https://github.com/Robbyant/lingbot-map-v2 | `078b54485830c74ab1d3797667073e3e8353f3b9` | CC BY-NC 4.0 |

- 校验值（目录树 SHA-256）：`a15ec98c38f98764dbcde0532036c1f1de05b6b204e4338e879dfcbebd8e4afe`；
  `prepare` 获取代码后按 `tree_digest` 校验。

## 模型

| 名称 | ModelScope ID | 固定版本 | 大小 | 许可证 |
|---|---|---|---|---|
| LingBot-Map 2.0 Base Streaming | `Robbyant/lingbot-map-v2` | `984dcffb664bcd6deabb61645ab9cbb4b0ef7b8d` | 约 4.63 GB | CC BY-NC 4.0 |

- 权重文件：`model_weights.pt`
- 上游校验值：`SHA256SUMS` 中声明
  `d3ae62a09d3caaeb0947c4372f6fb23a4c0e85304867fa9702948ba030310e27`
  （2026-11-27 于宿主机缓存实测通过）
- 本地缓存：宿主机 `~/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2`
  由入口脚本复制到 `models/Robbyant/lingbot-map-v2/` 后使用。

## 许可证与非商用提示

模型权重采用 **CC BY-NC 4.0**；模型内含/衍生自以下组件，各自保留上游许可：

- DINOv3 License（`LICENSES/DINOv3-License.txt`）
- FAIR Noncommercial Research License v1（`LICENSES/FAIR-Noncommercial-Research-License-v1.txt`）
- Apache 2.0（`LICENSES/Apache-2.0.txt`）
- 上游第三方声明：https://github.com/Robbyant/lingbot-map-v2/blob/main/LICENSES/THIRD_PARTY.md

因此本项目仅用于**内部研究与测试**；商用前必须另行合规评估。

## ModelScope 不可得例外登记模板

仅当资产在 ModelScope 上确实不存在时填写，并与 `assets/inventory.yaml` 的
`exception_reason` 保持一致：

```yaml
- asset: <asset-id>
  reason: <为何 ModelScope 不可得>
  alternative_source: <替代来源>
  revision: <固定版本>
  checksum: <sha256>
  approved_by: <审批人>
  approved_at: <YYYY-MM-DD>
```
