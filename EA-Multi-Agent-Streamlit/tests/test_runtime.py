from pathlib import Path

from ea_multi_agent_streamlit.runtime import detect_runtime


def test_local_mode_without_snowflake_token(tmp_path: Path):
    runtime = detect_runtime(
        token_path=tmp_path / "missing-token",
        environment={"SNOWFLAKE_HOST": "account.snowflakecomputing.com"},
    )
    assert runtime.mode == "local_sso"
    assert not runtime.is_container


def test_container_mode_requires_token_and_host(tmp_path: Path):
    token_path = tmp_path / "token"
    token_path.write_text("test-token", encoding="utf-8")
    runtime = detect_runtime(
        token_path=token_path,
        environment={"SNOWFLAKE_HOST": "account.snowflakecomputing.com"},
    )
    assert runtime.is_container
    assert runtime.snowflake_host == "account.snowflakecomputing.com"
    assert runtime.token_path == token_path


def test_token_without_host_does_not_enable_container_mode(tmp_path: Path):
    token_path = tmp_path / "token"
    token_path.write_text("test-token", encoding="utf-8")
    runtime = detect_runtime(token_path=token_path, environment={})
    assert runtime.mode == "local_sso"
