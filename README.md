# 配配 · Peipei

在自己的 Mac 上建立、命名和复用自己的声音。包含可点击的网页工作台，以及供 Codex、Claude Code 等助手使用的完整 **kaikou Skill**。

首次建立一次音色，之后按名称选择声音、输入新文案，就能生成下一段配音。

[公开网页入口](https://budengdogo0520-ship-it.github.io/peipei/)提供功能说明、文案准备、下载安装及本机工作台入口。实际克隆与声音生成在 Mac 本地完成。

## 可以做什么

- **首次建音色**：检查环境 → 用户选择模型 → 听语气示范 → 多种语气各录多遍 → 生成匿名候选 → 盲听选择 → 新文案验证 → 命名保存。
- **日常配音**：选已保存音色 → 输入新文案 → 本地生成 → 试听与调整 → 导出 WAV 和处理报告。
- **我的音色**：查看、试听参考、重命名，按「我的日常聊天版」「我的讲故事版」等名称切换。
- **语气示范**：讲解、聊天、讲故事、正式播音、中英夹杂与开场六种示范，配有节奏提示与实际音频波形。

保留真人原声对照、匿名盲听后揭晓。逐项打分可以跳过，听完直接选择；正式保存仍需本人试听验证并确认满意。

## 环境要求

- Apple Silicon Mac。当前统一克隆后端为 **Qwen3-TTS Base / MLX**，其他平台尚未接入完整配音流程。
- 推荐 Python **3.12**；安装入口要求 Python 3.10 或更高版本。
- `ffmpeg`、`ffprobe` 在 PATH 中可用。已安装 Homebrew 时可运行 `brew install ffmpeg`，也可按 [FFmpeg 官方下载说明](https://ffmpeg.org/download.html) 安装。
- 首次安装依赖、按需下载模型需要网络；使用完整本地权重时不需要付费 TTS API。
- 16 GB 内存可先考虑 8bit 选项。模型实际占用、速度与听感取决于机器和文案，以本机检查及试听为准。

## 安装和启动网页

```bash
git clone https://github.com/budengdogo0520-ship-it/peipei.git
cd peipei
zsh 安装.command
zsh 配配.command
```

按终端显示的本机地址打开网页，通常是 `http://127.0.0.1:8767`。端口被占用时会显示另一个可用端口。保持终端运行，按 `Control+C` 结束服务。

安装脚本只创建 `.venv`、安装 Python 依赖并检查环境，**不会默认下载或选择克隆模型**。若缺少 FFmpeg，先补齐再开始生成。

也可以手动安装：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python .agents/skills/kaikou/tools/doctor.py
python .agents/skills/kaikou/tools/web/server.py
```

## 第一次与以后分别怎么用

**第一次：** 点击「首次建音色」，查看模型说明并选择，再确认开始。先到「语气示范」准备并试听示范，再打开录音页录制；五种必录语气各三遍，正式播音可追加。保留房间声、原声对照句和自由说话。录齐后输入未录过的新稿生成候选，在盲听页直接选满意的一版；用另一段新稿验证，满意后命名保存。

**以后：** 点击「日常配音」，选择保存过的名称，输入新文案，点击「生成配音」。不必重新录音或建立音色。完成后在结果区试听、下载 WAV，查看处理报告。

当前提供 `qwen-8bit` 和 `qwen-bf16` 两种 Qwen3-TTS Base 权重配置，不代表首次下载后就会自动有音色。未完整下载的模型需用户勾选允许下载。VoxCPM、LongCat 的文档片段仅为历史示例，未接入统一流程，MiniMax API 也未接入。

## 附带的 Skill

完整入口为 [`.agents/skills/kaikou/SKILL.md`](.agents/skills/kaikou/SKILL.md)，同目录包含工具、分步文档和测试。内部名称保留 `kaikou`，展示名称为「配配」。

- **在这个仓库中使用 Codex：** 打开仓库后说「用配配帮我建立自己的音色」或「用配配，调用我的日常聊天版，为这段新文案配音」。
- **安装到 Codex 的个人 Skill 目录：** 先确认目标目录没有旧版，再复制整个 `kaikou` 目录到 `~/.codex/skills/kaikou/`。
- **Claude Code：** 复制同一个完整目录到 `~/.claude/skills/kaikou/`。本版本的本地验证在 Codex 与 macOS 上完成，其他助手的发现方式需按其约定配置。
- 把本仓库链接交给支持 Skill 的助手，并说明「安装其中的 `.agents/skills/kaikou`」，也可以由助手完成复制。

Skill 依赖同目录的 `tools/` 和 `docs/`，单独复制 `SKILL.md` 无法运行。全局安装后仍需在实际工作目录中使用已装好依赖的 Python 环境；也可以继续使用本仓库的 `.venv`。

## 文件保存在哪里

| 内容 | 默认位置 | 用途 |
| --- | --- | --- |
| 可复用音色包 | `voices/<音色名称>/` | 参考音频、逐字稿、模型与生成配置；以后按名称调用 |
| 网页会话、录音、候选、验证 | `.kaikou/web/sessions/` | 建立音色过程和验证记录 |
| 本次配音成品 | `.kaikou/web/deliveries/` | 当前文案的 WAV、逐句产物与处理报告 |
| 系统语气示范 | `.kaikou/web/demos/` | 录音前参考，不作为个人克隆语料 |
| 模型配置 | `.agents/skills/kaikou/tools/models.json` | 可复制到 `.kaikou/models.json` 自定义 |

通用模型可能位于配置的 `.runtime/models/` 路径或 Hugging Face 本机缓存；音色包不会复制整份模型权重。迁移音色包时需修正模型路径并重新试听。

原始录音、个人音色包、模型、生成成品和凭据都已从公开仓库排除。使用者在本机生成这些文件；备份请另行安排，不要提交到公开仓库。

## 开发与验证

```bash
source .venv/bin/activate
python -m unittest discover -s .agents/skills/kaikou/tests -p 'test_*.py' -v
node --check .agents/skills/kaikou/tools/ui.js
```

现有 21 项回归测试覆盖模型前置选择、模型完整性、盲听匿名状态、无评分选择、验证保存、缓存和网页访问边界等，不需要下载模型或使用真实个人录音。Node 仅用于可选的网页脚本语法检查，不是日常配音依赖。

两条流程、模型替换和音色包细节见 [流程说明](.agents/skills/kaikou/docs/00_流程与音色包.md)。当前网页和后端在本机运行；本仓库用于公开分发源码和 Skill，不是无需本地环境的在线克隆服务，GitHub Pages 也不能运行 Python / MLX 推理。

## 来源和许可

本项目基于 [syydaniel/kaikou](https://github.com/syydaniel/kaikou) 修改，保留原作者 Yiyang 的署名。代码采用 MIT，原 Skill 与文档沿用 CC BY 4.0，详见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。克隆他人声音前需取得本人同意。
