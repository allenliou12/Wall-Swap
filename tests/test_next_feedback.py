"""Next Wallpaper shows it is working: the tray icon dims while a wallpaper is fetched, and a click that didn't
change it says so."""
import pytest

import wallpaper_changer as wc


class FakeIcon:
    """Records what the tray showed: (dimmed?, tooltip) each time the icon or tooltip changed."""

    def __init__(self, app):
        self.app = app
        self.seen = []
        self._title = ""

    @property
    def icon(self):
        return None

    @icon.setter
    def icon(self, image):
        self.seen.append(("icon", image.getchannel("A").getextrema()[1]))

    @property
    def title(self):
        return self._title

    @title.setter
    def title(self, text):
        self._title = text
        self.seen.append(("title", text))

    def update_menu(self):
        self.seen.append(("menu", self.app.status_text()))


@pytest.fixture
def app(monkeypatch, tmp_path):
    app = wc.WallSwapApp()
    app.icon = FakeIcon(app)
    app.notes = []
    app.during_fetch = []
    monkeypatch.setattr(wc, "set_wallpaper", lambda path: None)
    monkeypatch.setattr(wc, "set_lock_screen", lambda path: None)
    monkeypatch.setattr(wc, "is_fullscreen_app_running", lambda: False)
    monkeypatch.setattr(wc, "menu_is_open", lambda: False)
    monkeypatch.setattr(wc.settings, "reload", lambda: True)
    monkeypatch.setattr(app, "notify", lambda message, title="WallSwap": app.notes.append(message))
    app.fetch_result = wc.Wallpaper(str(tmp_path / "w.jpg"), "wallhaven", "Misty Castle")

    def fetch(online=True):
        app.during_fetch.append((app.busy, app.status_text(), app.icon.title))
        return app.fetch_result

    monkeypatch.setattr(wc, "get_new_wallpaper", fetch)
    return app


@pytest.mark.parametrize("outcome, says_something", [
    ("failed", True), ("nothing", True), ("skipped", True), ("set", False), ("busy", False),
])
def test_only_a_click_that_did_not_change_the_wallpaper_is_told(outcome, says_something):
    assert (wc.next_failed_message(outcome) is not None) == says_something


def test_the_icon_dims_while_fetching_and_comes_back_after(app):
    assert app._change_wallpaper() == "set"
    assert app.during_fetch == [(True, wc.BUSY_TEXT, f"WallSwap: {wc.BUSY_TEXT}")]
    assert not app.busy
    icons = [alpha for kind, alpha in app.icon.seen if kind == "icon"]
    assert icons[0] < icons[-1] == 255  # dimmed, then back to full
    assert app.icon.title == "WallSwap: Misty Castle"
    assert ("menu", wc.BUSY_TEXT) in app.icon.seen
    assert app.status_text().startswith("Next change in")


def test_a_failed_click_is_told_and_the_tooltip_goes_back(app):
    app.fetch_result = None
    app._next_by_hand()
    assert app.notes == [wc.next_failed_message("failed")]
    assert not app.busy and app.icon.title == f"WallSwap {wc.APP_VERSION}"


def test_a_click_that_worked_says_nothing(app):
    app._next_by_hand()
    assert app.notes == [] and app.current.title == "Misty Castle"


def test_a_click_while_a_change_runs_says_nothing(app):
    app.change_lock.acquire()
    try:
        app._next_by_hand()
    finally:
        app.change_lock.release()
    assert app.notes == [] and app.during_fetch == []


def test_a_skipped_change_never_touches_the_icon(app, monkeypatch):
    # The timer checks every minute while a game is in front; the icon must not flicker each time
    monkeypatch.setattr(wc, "is_fullscreen_app_running", lambda: True)
    monkeypatch.setitem(wc.settings.data, "pause_in_fullscreen", True)
    assert app._change_wallpaper(gentle=True) == "skipped"
    assert app.icon.seen == [] and app.notes == []


def test_a_broken_icon_update_never_stops_the_change(app, monkeypatch):
    monkeypatch.setattr(app, "create_tray_icon", lambda: 1 / 0)
    assert app._change_wallpaper() == "set"
    assert not app.busy
