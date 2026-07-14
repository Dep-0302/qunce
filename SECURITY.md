# Security Policy / 安全策略

## Supported version / 支持版本

Security fixes target the latest code on `main`.

## Reporting a vulnerability / 报告漏洞

Use GitHub’s **Security → Report a vulnerability** private reporting form. Do not open a public issue for an unpatched vulnerability.

Please include the affected file or workflow, impact, minimal reproduction, and a safe remediation suggestion. Never include real credentials, browser sessions, private model logs, or customer data.

Qunce can invoke locally authenticated model CLIs. A report is security-relevant when it can cross the user-approved file scope, expose private inputs, bypass model-role isolation, or turn a failed model call into a false success.
