# Codex 工作流技能

每个技能都能单独安装。点击技能名称看用法，点击右侧 ZIP 下载最新正式版。要复现某个旧版本，请从 [发布记录](https://github.com/16994y-lab/codex-workflow-skills/releases) 选择对应的版本号。

| 技能 | 适用场景 | 独立下载 |
| --- | --- | --- |
| [项目启动与交接](project-kickoff/SKILL.md) | 定首版范围、验收标准和接手后的第一步 | [project-kickoff.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/project-kickoff.zip) |
| [人工复核协作](human-review-collaboration/SKILL.md) | 把证据按编号交给人复核，处理漏答、更正与重复回复 | [human-review-collaboration.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/human-review-collaboration.zip) |
| [算力与 Colab 执行](compute-colab-runner/SKILL.md) | 评估本机资源和云端预算，规划运行、中断与恢复 | [compute-colab-runner.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/compute-colab-runner.zip) |
| [Windows 弹窗与自启动排查](windows-popup-audit/SKILL.md) | 查弹窗和浏览器唤起来源，复查开关、运行时长和句柄趋势 | [windows-popup-audit.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/windows-popup-audit.zip) |
| [项目接管与迁移核验](project-migration-audit/SKILL.md) | 审查交接材料，预检复制范围，比对两份文件清单 | [project-migration-audit.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/project-migration-audit.zip) |
| [实验报告整理与核查](experiment-report-workflow/SKILL.md) | 按评分点核对记录、结论和模板，标明缺失证据 | [experiment-report-workflow.zip](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/experiment-report-workflow.zip) |

**如何选择**　想定项目目标和首版验收标准，选“项目启动与交接”。换电脑、换工作目录或需要核对另一位 AI 留下的文件，选“项目接管与迁移核验”。

**只想用提示词**　可以直接复制 [Windows 排查](windows-popup-audit/PROMPT.md)、[迁移与交接](project-migration-audit/PROMPT.md) 或 [实验报告核查](experiment-report-workflow/PROMPT.md) 的示例。

## 安装一个技能

1. 下载所需的 ZIP。GitHub 自动提供的 `Source code` 包含整个仓库。上表每个 ZIP 只包含一个技能及其所需文件。
2. 可用同一版本的 [SHA256SUMS.txt](https://github.com/16994y-lab/codex-workflow-skills/releases/latest/download/SHA256SUMS.txt) 核对下载文件。例如在 PowerShell 中运行 `Get-FileHash .\windows-popup-audit.zip -Algorithm SHA256`，与清单中同名文件的值对照，忽略大小写。
3. 解压后找到直接包含 `SKILL.md` 的文件夹，将该文件夹整体复制到 Codex 的技能目录。默认目录在 Windows 上为 `%USERPROFILE%\.codex\skills\`，在 macOS 或 Linux 上为 `~/.codex/skills/`。若设置了 `CODEX_HOME`，使用其下的 `skills` 目录。已有同名目录时先备份到技能目录之外，检查本地改动，避免直接覆盖。
4. 以 Windows 排查为例，最终应能看到 `skills/windows-popup-audit/SKILL.md`。避免出现两层同名目录。保留压缩包内的其他文件，安装无需运行脚本。重启 Codex 后在新对话中输入下列示例之一。

## 第一次使用

- 使用 `$project-kickoff` 规划一个社区图书借阅工具，给出首版范围和验收标准。
- 使用 `$human-review-collaboration` 把这批样本整理成可逐项确认的审核清单，区分事实判断和执行批准。
- 使用 `$compute-colab-runner` 评估图像分类实验适合本机还是 Colab。预算为零，本次只评估。
- 使用 `$windows-popup-audit` 只读检查弹窗和浏览器自行打开的原因，核对开机时长及 System 句柄趋势，保留打印扫描和原有监测。
- 使用 `$project-migration-audit` 只读审计交接包，核对哪些成果能沿用、哪些仍需验证，先不复制文件。
- 使用 `$experiment-report-workflow` 对照题目、报告模板和已有记录，指出缺少证据的结论。只给修改建议。

## 可选工具与验证

- 算力检查使用 Python 3.8+ 标准库。默认隐藏项目和解释器路径。NVIDIA 查询依赖 `nvidia-smi`，电池检查适用于 Windows。对外分享前仍须核对硬件和软件版本等信息。
- [Windows 快照与趋势统计](windows-popup-audit/references/evidence.md) 分别使用 Windows 上的 PowerShell 5.1+ 和 Python 3.9+。快照只读，CSV 统计离线执行，均不安装后台任务。
- [迁移清单比对](project-migration-audit/references/verification.md) 使用 Python 3.9+ 标准库。仅比较用户提供的两份 CSV。清单相符不能证明运行入口和权限已经验证。
- 使用完整源码时，在仓库根目录运行 `python -B -m unittest discover -s tests` 可执行合成样例测试。独立 ZIP 无需下载测试目录。

## 许可

仓库中的技能采用 [MIT 许可](LICENSE)。
