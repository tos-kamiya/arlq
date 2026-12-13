import pytest

from arlq import i18n


@pytest.fixture(autouse=True)
def english_messages():
    """Run every test in English and restore the language afterwards, so a
    test that sets the language from the environment (such as LANG=ja_JP)
    cannot change the messages later tests see."""
    previous_language = i18n.get_language()
    i18n.set_language("en")
    yield
    i18n.set_language(previous_language)


@pytest.fixture(autouse=True)
def isolated_settings_file(monkeypatch, tmp_path):
    """Keep tests independent of the user's saved settings.json."""
    monkeypatch.setattr("arlq.settings.settings_path", lambda: tmp_path / "settings.json")


@pytest.fixture(autouse=True)
def stub_letter_images(monkeypatch):
    """Character letters come from a font texture, which needs OpenGL; give
    the sprite frontend a stand-in image per character instead."""
    from types import SimpleNamespace

    images = {}

    def letter_image(self, char):
        return images.setdefault(char, SimpleNamespace(width=10, height=10, letter=char))

    monkeypatch.setattr("arlq.sprites.sprite_funcs.SpriteUI._letter_image", letter_image)
