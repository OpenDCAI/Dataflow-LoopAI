# DF Lite

运行完整 LoopAI 闭环时，读取 `skills/loopai-loop/SKILL.md`；外层的数据调度说明在
`skills/obtainer/SKILL.md`。五个 MCP worker 会自动加载各自的职责 skill。

本目录是独立源码根，使用自己的 `loopai` 包。安装与 MCP 启动见 `README.md`。
修改代码时按实际模块读取文件，无需加载全部业务 skills。
