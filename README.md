# Codex 工作流技能

四个可独立安装的技能，覆盖项目启动与交接、人工复核、算力规划和 Windows 弹窗排查。可以只安装需要的一项。

| 技能 | 什么时候用 | 交付 |
| --- | --- | --- |
| [项目启动与交接](project-kickoff/SKILL.md) | 新项目开工、接手已有项目或明确重定范围时 | 最小可验收结果、工作范围、验证方式和接手入口 |
| [人工复核协作](human-review-collaboration/SKILL.md) | 准备需要真人判断的材料、收集标注或处理审核反馈时 | 可直接判断的证据、具体问题和结果记录 |
| [算力与 Colab 执行](compute-colab-runner/SKILL.md) | 需要比较本机和云端资源，或准备可续跑的计算任务时 | 资源评估、运行计划、保存与恢复步骤 |
| [Windows 弹窗与自启动排查](windows-popup-audit/SKILL.md) | 弹窗反复出现、浏览器自行打开，或想核对开机时长与句柄增长 | 窗口归属、启动线索、设置恢复测试和句柄趋势 |

只想复制提示词？打开 [Windows 排查提示词](windows-popup-audit/PROMPT.md)，从只读检查开始。已有明确处理范围时可以追加第二段。

## 安装和使用

从 [主分支 ZIP](https://github.com/16994y-lab/codex-workflow-skills/archive/refs/heads/main.zip) 解压并复制所需的技能目录，或在 [Releases](https://github.com/16994y-lab/codex-workflow-skills/releases) 选择已有的独立安装包。将同名目录放入 Codex 使用的技能目录，保留目录结构，使 `SKILL.md` 可以找到它引用的文件。

以下示例可直接用于新会话。

- 使用 `$project-kickoff` 规划一个社区图书借阅小工具，给出首版范围和验收标准。
- 使用 `$human-review-collaboration` 把这批模拟样本整理成可以逐项确认的审核清单，区分事实判断和执行批准。
- 使用 `$compute-colab-runner` 检查一个小型图像分类实验适合本机还是 Colab。预算为零，本次只评估。
- 使用 `$windows-popup-audit` 只读检查这台电脑右下角的弹窗和浏览器自行打开的原因，核对开机时长及 System 句柄趋势，保留打印扫描和现有监测。

算力技能提供可选的本机检查脚本，仅依赖 Python 标准库。NVIDIA 查询需要系统能找到 `nvidia-smi`。电池和供电检查目前适用于 Windows。脚本输出可能含本地路径和设备信息，分享报告前请移除这些字段。

Windows 技能可独立阅读。可选脚本提供一次性本机快照和离线 CSV 统计，不会自动修改配置或安装常驻监控。详见[使用说明与合成样例](windows-popup-audit/references/evidence.md)。

## 许可

仓库中的技能采用 [MIT 许可](LICENSE)。
