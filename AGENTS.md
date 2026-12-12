# AGENTS.md — Codex 项目入口

项目规范统一从 [.claude/CLAUDE.md](.claude/CLAUDE.md) 进入。

## 语言和本地文件

始终使用中文与用户交流，除非用户明确要求其他语言。用户提供绝对路径时优先直接读取，读取失败后再根据实际错误处理。

## 项目规则入口

1. 读取 [.claude/CLAUDE.md](.claude/CLAUDE.md)。
2. 读取 [.claude/memory/MEMORY.md](.claude/memory/MEMORY.md)。
3. 按当前任务继续读取对应专题文件及其引用的 SOP、规范、示例和实际输入。

分析或修改代码前检查 Git 分支和工作区。保留现有修改，只有用户明确要求时才提交 Git。项目记忆按其入口中的要求维护。
