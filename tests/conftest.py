import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "remote"))


@pytest.fixture(autouse=True)
def forest(tmp_path_factory, monkeypatch):
    """a forest.json of its own for each test, on a box with the name that Batocera gives"""
    import accent, home, settings

    folder = tmp_path_factory.mktemp("system")
    monkeypatch.setattr(accent, "FILE", str(folder / "forest.json"))
    monkeypatch.setattr(accent, "COMMAND", "")
    monkeypatch.setattr(settings, "BEFORE", str(folder / "settings.json"))
    monkeypatch.setattr(home, "host", lambda: "BATOCERA")
    return folder / "forest.json"
