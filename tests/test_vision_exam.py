from pathlib import Path
import base64

from PIL import Image

from motorlocal.core.vision_exam import (
    DEFAULT_MODEL,
    build_request_payload,
    extract_response_text,
    image_to_data_url,
)


def test_image_to_data_url_encodes_selected_photo(tmp_path: Path):
    path = tmp_path / "test.png"
    Image.new("RGB", (20, 10), (120, 40, 80)).save(path)
    data_url = image_to_data_url(path)
    prefix, encoded = data_url.split(",", 1)
    assert prefix == "data:image/jpeg;base64"
    assert len(base64.b64decode(encoded)) > 0


def test_exam_payload_has_one_image_and_no_library_context():
    payload = build_request_payload(DEFAULT_MODEL, "data:image/jpeg;base64,abc")
    assert payload["store"] is False
    content = payload["input"][0]["content"]
    assert [item["type"] for item in content] == ["input_text", "input_image"]
    assert "library" not in str(payload).lower()
    assert "hair_references" not in str(payload)


def test_extract_response_text_from_responses_api_shape():
    response = {
        "output": [{
            "type": "message",
            "content": [{"type": "output_text", "text": "Cabello castaño, largo y ondulado."}],
        }]
    }
    assert extract_response_text(response) == "Cabello castaño, largo y ondulado."


def test_extract_response_text_prefers_output_text():
    assert extract_response_text({"output_text": "Descripción"}) == "Descripción"
