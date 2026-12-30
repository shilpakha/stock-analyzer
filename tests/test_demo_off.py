import data
import demo
import store


def test_the_normal_app_is_not_in_demo_mode():
    assert not demo.ON
    assert data.SOURCE == "Yahoo Finance" and data.INDEX_SYMBOL == "^NSEI"


def test_the_normal_app_still_saves_to_its_file(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path)
    store.watch("TCS.NS", "TCS")
    assert (tmp_path / "portfolio.json").exists()
    assert store.load()["watchlist"] == [{"symbol": "TCS.NS", "name": "TCS"}]
