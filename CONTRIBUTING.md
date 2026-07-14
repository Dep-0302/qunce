# Contributing / 参与贡献

感谢你改进群策。Please keep contributions focused on the thinking and decision layer.

## Before a pull request / 提交前

- Open an issue before large behavior or protocol changes.
- Never commit credentials, model-session data, private prompts, real `runs/`, or personal paths.
- Preserve the boundary: Qunce produces a decision brief and must not start execution automatically.
- Keep GPT, Gemini / Antigravity, and Claude responsibilities explicit; do not simulate a missing model silently.

## Validation / 验证

```bash
export QUNCE_ROOT="$(pwd)/脚手架"
python3 -m unittest discover -s "$QUNCE_ROOT/tests" -v
bash -n "$QUNCE_ROOT/bin/call.sh" "$QUNCE_ROOT/bin/new_run.sh" "$QUNCE_ROOT/bin/preflight.sh"
```

Tests must not call real models unless the pull request explicitly documents why and how cost and data exposure are controlled.

## Pull-request checklist / PR 检查

- Explain the problem, user impact, and changed boundary.
- Include test evidence and any known limitation.
- Update README or protocol documentation when behavior changes.
- Keep generated outputs and local runtime evidence out of Git.
