import streamlit

import config


def test_setting_prefers_environment_over_streamlit_secret(monkeypatch):
    monkeypatch.setattr(streamlit, "secrets", {"TEXT2UML_TEST_SETTING": "secret-value"})
    monkeypatch.setenv("TEXT2UML_TEST_SETTING", "environment-value")

    assert config._setting("TEXT2UML_TEST_SETTING") == "environment-value"


def test_setting_reads_streamlit_secret_when_environment_is_missing(monkeypatch):
    monkeypatch.delenv("TEXT2UML_TEST_SETTING", raising=False)
    monkeypatch.setattr(streamlit, "secrets", {"TEXT2UML_TEST_SETTING": "secret-value"})

    assert config._setting("TEXT2UML_TEST_SETTING") == "secret-value"
