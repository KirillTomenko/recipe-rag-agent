from app.url_processing import chunk_text


def test_chunk_text_short_text_single_chunk():
    text = "Короткий текст рецепта."
    chunks = chunk_text(text, chunk_size=100, chunk_overlap=10)
    assert len(chunks) == 1
    assert "Короткий текст" in chunks[0]


def test_chunk_text_splits_long_text():
    paragraph = "Слово " * 300  # длинный текст
    chunks = chunk_text(paragraph, chunk_size=200, chunk_overlap=20)
    assert len(chunks) > 1
    # +1 допуск на символ переноса строки при склейке overlap с предыдущим чанком
    assert all(len(c) <= 200 + 20 + 1 for c in chunks)


def test_chunk_text_invalid_overlap_raises():
    import pytest

    with pytest.raises(ValueError):
        chunk_text("текст", chunk_size=100, chunk_overlap=200)
