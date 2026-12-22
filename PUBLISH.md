# 发布前检查

1. 在干净的源码目录执行 `uv run --locked agent-mem doctor` 和 `uv run --locked --extra test --extra vector python -m pytest -q`。
2. 运行 `uv run --locked --extra vector python scripts/check_vector.py` 检查实际默认模型。
3. 执行 `uv build`。在新的虚拟环境中从 wheel 安装，检查管理台静态文件、MCP 入口和 CLI 版本。
4. 确认源码包包含双语说明、许可证、测试和客户端指引。检查未包含本地配置、令牌、数据库、用户数据。
5. 在各目标系统上复核 CI。确认发布目标、版本号和授权后再执行远程操作。

历史宣传草稿保留在 article-zhihu.md。当前功能以 README 和测试结果为准。
