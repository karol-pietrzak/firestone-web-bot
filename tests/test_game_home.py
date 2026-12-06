"""Game.home(): the "Restart needed" popup is handled by reloading the page, not by its Refresh Now button."""

from pathlib import Path

import cv2

from firebot_web.game import Game

FIX = Path(__file__).parent / "fixtures"


class Session:
    class page:
        class keyboard:
            @staticmethod
            def press(key):
                pass


def make_game(screens):
    game = Game.__new__(Game)
    game.session, game.delay, game._reloading = Session(), 0, False
    game.clicks, game.reloads = [], 0
    game.shot = lambda: screens[0]
    game.click = lambda point, wait=None: game.clicks.append(point)
    game.sleep = lambda s: None

    def reload_game(timeout=120):
        game.reloads += 1
        screens[0] = cv2.imread(str(FIX / "back3.png"))
        return True
    game.reload_game = reload_game
    return game


def test_restart_needed_reloads_the_page():
    game = make_game([cv2.imread(str(FIX / "restart_needed.png"))])
    game.home()
    assert game.reloads == 1
    assert game.clicks == []          # Refresh Now is not pressed


def test_new_hero_banner_is_clicked_away():
    game = make_game([cv2.imread(str(FIX / "new_hero.png"))])
    screens = [cv2.imread(str(FIX / "new_hero.png"))]
    game.shot = lambda: screens[0]

    def click(point, wait=None):
        game.clicks.append(point)
        screens[0] = cv2.imread(str(FIX / "back3.png"))
    game.click = click
    game.home()
    assert game.clicks == [(640, 100)]
