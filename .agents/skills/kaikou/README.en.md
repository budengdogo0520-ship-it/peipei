# Peipei · Kaikou Skill

Peipei is a local voice-cloning and narration workbench with a complete AI-assistant skill. The internal skill ID remains `kaikou`.

See the [repository README](../../../README.md) for installation, launch commands, data locations and current limitations. Start the assistant workflow with [SKILL.md](SKILL.md); keep this entire directory, including `tools/` and `docs/`.

The integrated backend supports Qwen3-TTS Base via MLX on Apple Silicon Macs, with 8bit and bf16 weight configurations. First-time setup requires an explicit model choice. Listen to style examples, record multiple takes, compare anonymous candidates, choose with optional ratings, validate on new text and save a named voice package. Daily narration reuses that package without repeating enrollment.

Personal audio, voice packages, generated outputs and model weights are not included. This is source distribution for a local app, not a hosted inference service.

Based on [syydaniel/kaikou](https://github.com/syydaniel/kaikou), by Yiyang. Original notices are retained; see [LICENSE](LICENSE) and [NOTICE](../../../NOTICE.md).
