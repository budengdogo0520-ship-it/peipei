# 配配 Skill（kaikou）

配配的完整 Skill：首次明确选择模型，听示范后录制多语气参考，匿名盲听直接选择，新稿验证后命名保存；日常按名称复用已有音色。

安装、环境要求、网页启动和公开版说明见[仓库首页](../../../README.md)。这个目录需整体保留，不能只复制 `SKILL.md`。

- AI 助手入口：[SKILL.md](SKILL.md)
- 两条流程、配置与产物：[docs/00_流程与音色包.md](docs/00_流程与音色包.md)
- 网页服务：`tools/web/server.py`
- 配置：`tools/models.json`
- 回归测试：`tests/`

网页包含首次建音色、语气示范、我的音色、日常配音四个入口。当前统一克隆后端实际支持 Qwen3-TTS Base / MLX（8bit、bf16 权重配置），需要 Apple Silicon Mac。评分可跳过；候选选定后才揭晓配置；正式保存需用户确认验证结果。

基于 [syydaniel/kaikou](https://github.com/syydaniel/kaikou) 修改，原作者 Yiyang。保留随附 LICENSE；完整归属与修改说明见[NOTICE.md](../../../NOTICE.md)。
