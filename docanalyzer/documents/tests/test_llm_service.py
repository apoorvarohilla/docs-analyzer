import json

import pytest
import requests

from documents.services.llm_service import (
    _extract_json,
    _call_llm_with_retry,
    analyze_document,
    LLMServiceError,
)


def test_extract_json_parses_clean_json():
    raw = '{"title": "T", "summary": "S", "keywords": ["a"], "language": "English", "word_count": 5}'
    result = _extract_json(raw)
    assert result["title"] == "T"


def test_extract_json_strips_markdown_code_fences():
    raw = '```json\n{"title": "T", "summary": "S"}\n```'
    result = _extract_json(raw)
    assert result["title"] == "T"


def test_extract_json_extracts_object_from_surrounding_text():
    raw = 'Here is the result:\n{"title": "T", "summary": "S"}\nHope this helps!'
    result = _extract_json(raw)
    assert result["title"] == "T"


def test_extract_json_raises_on_unparseable_content():
    with pytest.raises(LLMServiceError):
        _extract_json("this is not json at all")


def test_call_llm_with_retry_retries_on_timeout(settings, mocker):
    settings.LLM_PROVIDER = "anthropic"
    settings.LLM_MAX_RETRIES = 3
    settings.LLM_RETRY_BACKOFF_SECONDS = 0  # no real sleeping in tests

    mock_provider = mocker.patch(
        "documents.services.llm_service._PROVIDERS",
        {"anthropic": mocker.Mock(side_effect=[requests.Timeout(), requests.Timeout(), "success"])},
    )
    mocker.patch("documents.services.llm_service.time.sleep", return_value=None)

    result = _call_llm_with_retry("prompt")

    assert result == "success"


def test_call_llm_with_retry_raises_after_exhausting_retries(settings, mocker):
    settings.LLM_PROVIDER = "anthropic"
    settings.LLM_MAX_RETRIES = 2
    settings.LLM_RETRY_BACKOFF_SECONDS = 0

    mocker.patch(
        "documents.services.llm_service._PROVIDERS",
        {"anthropic": mocker.Mock(side_effect=requests.ConnectionError("down"))},
    )
    mocker.patch("documents.services.llm_service.time.sleep", return_value=None)

    with pytest.raises(LLMServiceError):
        _call_llm_with_retry("prompt")


def test_call_llm_with_retry_does_not_retry_config_errors(settings, mocker):
    settings.LLM_PROVIDER = "anthropic"
    settings.LLM_MAX_RETRIES = 3

    mock_fn = mocker.Mock(side_effect=LLMServiceError("ANTHROPIC_API_KEY is not configured."))
    mocker.patch("documents.services.llm_service._PROVIDERS", {"anthropic": mock_fn})

    with pytest.raises(LLMServiceError):
        _call_llm_with_retry("prompt")

    assert mock_fn.call_count == 1


def test_analyze_document_returns_structured_result(mocker):
    mock_raw = json.dumps(
        {
            "title": "Doc Title",
            "summary": "Doc summary.",
            "keywords": ["k1", "k2"],
            "language": "English",
            "word_count": 3,
        }
    )
    mocker.patch("documents.services.llm_service._call_llm_with_retry", return_value=mock_raw)

    result = analyze_document("some doc text here")

    assert result["title"] == "Doc Title"
    assert result["keywords"] == ["k1", "k2"]
    assert result["word_count"] == 3


def test_gemini_is_registered_as_a_provider():
    from documents.services.llm_service import _PROVIDERS

    assert "gemini" in _PROVIDERS


def test_call_gemini_parses_response_text(settings, mocker):
    settings.GEMINI_API_KEY = "fake-key"
    settings.GEMINI_MODEL = "gemini-2.0-flash"

    from documents.services.llm_service import _call_gemini

    mock_response = mocker.Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": '{"title": "T"}'}]}}]
    }
    mocker.patch("documents.services.llm_service.requests.post", return_value=mock_response)

    result = _call_gemini("prompt")

    assert result == '{"title": "T"}'


def test_call_gemini_raises_without_api_key(settings):
    settings.GEMINI_API_KEY = ""
    from documents.services.llm_service import _call_gemini

    with pytest.raises(LLMServiceError):
        _call_gemini("prompt")


def test_call_gemini_raises_on_empty_candidates(settings, mocker):
    settings.GEMINI_API_KEY = "fake-key"

    from documents.services.llm_service import _call_gemini

    mock_response = mocker.Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"candidates": []}
    mocker.patch("documents.services.llm_service.requests.post", return_value=mock_response)

    with pytest.raises(LLMServiceError):
        _call_gemini("prompt")


def test_analyze_document_raises_on_missing_keys(mocker):
    mock_raw = json.dumps({"title": "Only title"})
    mocker.patch("documents.services.llm_service._call_llm_with_retry", return_value=mock_raw)

    with pytest.raises(LLMServiceError):
        analyze_document("some doc text")
