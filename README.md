# 群策（Qunce）

群策是一个“三模型六帽”思考与决策系统：GPT 负责开题与证据裁决，Gemini 负责事实、反证、价值和替代路径，Claude 负责用户适配终审与薄包装配。它只帮助把问题想清楚，不自动进入施工执行。

## 当前版本

- 运行层：v0.3
- Skill 入口：`qunce` v1.2.0
- 支持入口：Hermes、WorkBuddy、Codex、Claude（宿主需能调用本机已登录的 `codex`、`agy`、`claude` CLI）

## 快速开始

```bash
export QUNCE_ROOT="$(pwd)/脚手架"
bash "$QUNCE_ROOT/bin/preflight.sh"
python3 -m unittest discover -s "$QUNCE_ROOT/tests" -v
```

把 `脚手架/integrations/qunce/SKILL.md` 安装或链接到宿主的 Skill 目录，并确保宿主环境中存在绝对路径变量 `QUNCE_ROOT`。触发句：

- `用群策帮我<问题>`
- `<问题>用群策处理`

运行细节见 [脚手架运行指南](脚手架/README_运行指南.md)。运行生成的 `脚手架/runs/` 不进入版本库。

## 安全边界

- 总控只负责编排，不能模拟缺席的模型席位。
- 不自动进入群力或执行阶段。
- 正式运行会调用本机已登录的模型 CLI，并写入本仓库的 `脚手架/runs/`。
- 不读取凭据、浏览器会话或无关敏感目录。
