from src.nlp.masking import mask_text


def test_masks_personal_data():
    text = "Email john@example.com, phone +91 98765 43210, passport AB1234567"
    masked = mask_text(text)
    assert "john@example.com" not in masked
    assert "98765" not in masked
    assert "AB1234567" not in masked
