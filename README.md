# 群策（Qunce）

[中文](#中文) · [English](#english) · [Français](#français) · [日本語](#日本語)

## 中文

群策是“三模型六帽”思考与决策层：GPT 负责开题与证据裁决，Gemini / Antigravity 负责事实、反证、价值和替代路径，Claude 负责用户适配终审与薄包装配。项目目的，是最大化发挥 Antigravity 的任务价值，通过多模型分工、交叉审查和独立验收提高整体准确性；把不同工作分配给更合适的模型，在有效降低高价值模型额度消耗的同时优化资源配置，并以更可靠、更准确的交付为最终标准。节省额度不能以牺牲准确性为代价。群策只帮助把问题想清楚，不自动进入施工执行。

## English

Qunce is a three-model, six-hat thinking and decision layer. GPT frames the question and judges evidence; Gemini through Antigravity handles facts, counterarguments, value analysis, and alternative paths; Claude performs the final user-fit review and packages the decision brief. The project aims to maximize the practical value of Antigravity, improve overall accuracy through model specialization, cross-review, and independent acceptance, and allocate work to the most suitable model. This resource allocation is designed to reduce consumption of high-value model quotas without trading away accuracy, with more reliable and accurate delivery as the final standard. Qunce clarifies decisions and never starts execution automatically.

## Français

Qunce est une couche de réflexion et de décision fondée sur trois modèles et six rôles. GPT cadre la question et arbitre les preuves ; Gemini, via Antigravity, traite les faits, les objections, la valeur et les pistes alternatives ; Claude vérifie l’adéquation au besoin de l’utilisateur et prépare la synthèse décisionnelle. Le projet vise à exploiter au maximum la valeur opérationnelle d’Antigravity, à améliorer la précision globale grâce à la spécialisation des modèles, à la revue croisée et à une validation indépendante, puis à attribuer chaque tâche au modèle le plus adapté. Cette répartition cherche à réduire efficacement la consommation des quotas des modèles à forte valeur sans sacrifier la précision, afin d’obtenir des livrables plus fiables. Qunce éclaire la décision et ne lance jamais automatiquement l’exécution.

## 日本語

Qunce は、3モデル・6つの役割で構成される思考・意思決定レイヤーです。GPT が論点整理と証拠判定を担当し、Gemini / Antigravity が事実確認、反証、価値分析、代替案の検討を行い、Claude がユーザー適合性の最終確認と意思決定パッケージの作成を担います。本プロジェクトの目的は、Antigravity の実務価値を最大限に引き出し、モデルごとの役割分担、相互レビュー、独立した検収によって全体の精度を高めることです。各作業を最適なモデルへ配分することで、高価値モデルのクォータ消費を効果的に抑えながら資源配分を最適化します。ただし、クォータ削減のために精度を犠牲にはせず、より正確で信頼できる成果を最終基準とします。Qunce は判断を支援しますが、自動的に実行工程へ進みません。

## 当前版本

- 运行层：v0.3
- Skill 入口：`qunce` v1.2.2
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
- Claude synth 默认有 300 秒墙钟上限；失败证据只保留在本地 `runs/` 中，不进入版本库。
- 不读取凭据、浏览器会话或无关敏感目录。
