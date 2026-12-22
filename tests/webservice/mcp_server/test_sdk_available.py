from importlib.metadata import version


def test_mcp_sdk_2x_installed():
    from mcp.server.mcpserver import MCPServer  # noqa: F401

    major, minor = (int(p) for p in version("mcp").split(".")[:2])
    assert (major, minor) >= (2, 3) and major < 3
