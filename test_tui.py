"""Tests for the Textual TUI, driven through Textual's test pilot."""
import asyncio
import json
import time
import unittest
from unittest import mock

from textual.widgets import ProgressBar, Static, TextArea
from textual.widgets._progress_bar import Bar

from tui import (
    ComputingScreen,
    ConfirmQuitScreen,
    MenuScreen,
    PasswordApp,
    RecoverInputScreen,
    ResultScreen,
)
import timelock
from test_timelock import VECTOR
from utils import format_keys, format_v2_keys

SIZE = (100, 32)
KNOWN_KEYS = json.dumps({"seed": "ab" * 32, "iterations": 1000}, indent=2)


async def wait_for_screen(pilot, screen_type, timeout=10.0):
    """Let the app run until its active screen is of screen_type."""
    async def poll():
        while not isinstance(pilot.app.screen, screen_type):
            await pilot.pause(0.05)
        return pilot.app.screen

    return await asyncio.wait_for(poll(), timeout)


def text_of(screen, selector):
    return str(screen.query_one(selector, Static).content)


async def open_recover_and_submit(pilot, keys_text):
    await pilot.click("#recover")
    screen = await wait_for_screen(pilot, RecoverInputScreen)
    screen.query_one("#keys", TextArea).text = keys_text
    await pilot.click("#start")
    await pilot.pause()
    return screen


class MenuTest(unittest.IsolatedAsyncioTestCase):
    async def test_menu_shows_options(self):
        app = PasswordApp()
        async with app.run_test(size=SIZE) as pilot:
            screen = pilot.app.screen
            for button_id in ("#generate", "#recover", "#quit"):
                self.assertIsNotNone(screen.query_one(button_id))

    async def test_menu_hints(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            hints = [str(h.content) for h in pilot.app.screen.query(".hint")]
            self.assertEqual(hints[:2], ["instant", "~12 h"])

    async def test_quit_from_menu_exits(self):
        app = PasswordApp()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.click("#quit")
            await pilot.pause()
        self.assertEqual(app.return_code, 0)
        self.assertFalse(app.is_running)


class RecoverFlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_recover_v2_key(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await open_recover_and_submit(pilot, format_v2_keys(VECTOR[0]))
            result = await wait_for_screen(pilot, ResultScreen)
            self.assertIn(VECTOR[1], text_of(result, "#password"))

    async def test_unknown_version_shows_error(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            screen = await open_recover_and_submit(pilot, '{"version": 3}')
            self.assertIs(pilot.app.screen, screen)
            self.assertNotEqual(text_of(screen, "#error").strip(), "")

    async def test_recover_known_key(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await open_recover_and_submit(pilot, KNOWN_KEYS)
            result = await wait_for_screen(pilot, ResultScreen)
            self.assertIn("f8442cf378e8c06", text_of(result, "#password"))

    async def test_keys_with_whitespace_accepted(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await open_recover_and_submit(pilot, "\n  " + KNOWN_KEYS + "  \n\n")
            result = await wait_for_screen(pilot, ResultScreen)
            self.assertIn("f8442cf378e8c06", text_of(result, "#password"))

    async def test_invalid_keys_show_error(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            screen = await open_recover_and_submit(pilot, "not json")
            self.assertIs(pilot.app.screen, screen)
            self.assertNotEqual(text_of(screen, "#error").strip(), "")

    async def test_json_that_is_not_keys_shows_error(self):
        for keys_text in ("42", "null", "[1, 2]", '"seed iterations"'):
            with self.subTest(keys_text=keys_text):
                async with PasswordApp().run_test(size=SIZE) as pilot:
                    screen = await open_recover_and_submit(pilot, keys_text)
                    self.assertIs(pilot.app.screen, screen)
                    self.assertNotEqual(text_of(screen, "#error").strip(), "")


class GenerateFlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_generate_flow(self):
        with mock.patch("config.calibrate_squarings", return_value=1000):
            async with PasswordApp().run_test(size=SIZE) as pilot:
                await pilot.click("#generate")
                result = await wait_for_screen(pilot, ResultScreen)
                self.assertRegex(text_of(result, "#password"), r"\b[0-9a-f]{15}\b")
                keys = text_of(result, "#keys-json")
                self.assertIn('"version": 2', keys)
                self.assertIn('"squarings": 1000', keys)


class CopyTest(unittest.IsolatedAsyncioTestCase):
    async def test_copy_falls_back_without_pbcopy(self):
        with mock.patch("tui.shutil.which", return_value=None), mock.patch.object(
            PasswordApp, "copy_to_clipboard"
        ) as copy:
            async with PasswordApp().run_test(size=SIZE) as pilot:
                await open_recover_and_submit(pilot, KNOWN_KEYS)
                await wait_for_screen(pilot, ResultScreen)
                await pilot.click("#copy-password")
                await pilot.pause()
        copy.assert_called_once_with("f8442cf378e8c06")


class QuitTest(unittest.IsolatedAsyncioTestCase):
    async def start_long_recovery(self, pilot):
        keys = json.dumps({"seed": "ab" * 32, "iterations": 2_000_000_000})
        await open_recover_and_submit(pilot, keys)
        screen = await wait_for_screen(pilot, ComputingScreen)

        async def first_update():
            while text_of(screen, "#percent") == "0.000%":
                await pilot.pause(0.05)

        await asyncio.wait_for(first_update(), 10)
        return screen

    async def test_quit_mid_computation_cancels(self):
        app = PasswordApp()

        async def run():
            async with app.run_test(size=SIZE) as pilot:
                await self.start_long_recovery(pilot)
                await pilot.press("q")
                await wait_for_screen(pilot, ConfirmQuitScreen)
                await pilot.click("#yes")
                await pilot.pause()

        await asyncio.wait_for(run(), 20)
        self.assertFalse(app.is_running)

    async def test_ui_stays_responsive_while_hashing(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await self.start_long_recovery(pilot)
            started = time.perf_counter()
            await pilot.press("q")
            await wait_for_screen(pilot, ConfirmQuitScreen)
            self.assertLess(time.perf_counter() - started, 0.5)
            await pilot.click("#yes")

    async def test_ctrl_q_mid_computation_asks(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await self.start_long_recovery(pilot)
            await pilot.press("ctrl+q")
            await pilot.pause()
            self.assertIsInstance(pilot.app.screen, ConfirmQuitScreen)
            self.assertTrue(pilot.app.is_running)
            await pilot.click("#yes")

    async def test_quit_declined_keeps_computing(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            screen = await self.start_long_recovery(pilot)
            await pilot.press("q")
            await wait_for_screen(pilot, ConfirmQuitScreen)
            await pilot.click("#no")
            await wait_for_screen(pilot, ComputingScreen)
            self.assertIs(pilot.app.screen, screen)
            before = text_of(screen, "#percent")

            async def advanced():
                while text_of(screen, "#percent") == before:
                    await pilot.pause(0.1)

            await asyncio.wait_for(advanced(), 10)
            pilot.app.exit()


class LayoutTest(unittest.IsolatedAsyncioTestCase):
    async def test_progress_bar_track_is_visible(self):
        with mock.patch.object(ComputingScreen, "compute"):
            async with PasswordApp().run_test(size=SIZE) as pilot:
                await pilot.app.push_screen(ComputingScreen("recover", keys={"seed": "ab" * 32, "iterations": 1000}))
                await pilot.pause()
                progress = pilot.app.screen.query_one(ProgressBar)
                track = progress.query_one(Bar)
                self.assertTrue(progress.region.contains_region(track.region))
                self.assertGreater(track.region.width, 0)

    async def test_every_panel_fits_80x24(self):
        screens = [
            MenuScreen(),
            RecoverInputScreen(),
            ComputingScreen("recover", keys={"seed": "ab" * 32, "iterations": 1000}),
            ResultScreen("f8442cf378e8c06", format_keys("ab" * 32, 123_456_789_012)),
            ResultScreen(
                "f8442cf378e8c06", format_v2_keys(timelock.create_puzzle(1000)[0])
            ),
        ]
        with mock.patch.object(ComputingScreen, "compute"):
            async with PasswordApp().run_test(size=(80, 24)) as pilot:
                for screen in screens:
                    await pilot.app.switch_screen(screen)
                    await pilot.pause()
                    panel = screen.query_one(".panel")
                    with self.subTest(screen=type(screen).__name__):
                        self.assertEqual(panel.max_scroll_y, 0)
                await pilot.app.push_screen(ConfirmQuitScreen())
                await pilot.pause()
                self.assertEqual(pilot.app.screen.query_one(".panel").max_scroll_y, 0)


class ComputingStatusTest(unittest.IsolatedAsyncioTestCase):
    async def status_and_speed(self, keys):
        with mock.patch.object(ComputingScreen, "compute"):
            async with PasswordApp().run_test(size=SIZE) as pilot:
                screen = ComputingScreen("recover", keys=keys)
                await pilot.app.push_screen(screen)
                await pilot.pause()
                screen.show_progress(6_400_000, 100_000_000, 1.0)
                return text_of(screen, "#status"), text_of(screen, "#speed")

    async def test_v1_keys_show_hashing(self):
        status, speed = await self.status_and_speed({"seed": "ab" * 32, "iterations": 1000})
        self.assertEqual(status, "hashing")
        self.assertEqual(speed, "6.4M hashes/s")

    async def test_v2_keys_show_squaring(self):
        keys = json.loads(format_v2_keys(VECTOR[0]))
        status, speed = await self.status_and_speed(keys)
        self.assertEqual(status, "squaring")
        self.assertEqual(speed, "6.4M squarings/s")


class GeneratedKeysNoticeTest(unittest.IsolatedAsyncioTestCase):
    async def test_generated_result_mentions_recovery_time(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            screen = ResultScreen(
                "f8442cf378e8c06", format_v2_keys(timelock.create_puzzle(1000)[0])
            )
            await pilot.app.switch_screen(screen)
            await pilot.pause()
            warning = text_of(screen, ".warning")
            self.assertIn("about 12 hours", warning)
            self.assertIn("at least 8", warning)


class UnsavedKeysTest(unittest.IsolatedAsyncioTestCase):
    async def show_generated_result(self, pilot):
        screen = ResultScreen("f8442cf378e8c06", format_keys("ab" * 32, 1000))
        await pilot.app.switch_screen(screen)
        await pilot.pause()
        return screen

    async def test_back_to_menu_with_uncopied_keys_asks(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            result = await self.show_generated_result(pilot)
            await pilot.click("#menu")
            await wait_for_screen(pilot, ConfirmQuitScreen)
            await pilot.click("#no")
            await pilot.pause()
            self.assertIs(pilot.app.screen, result)
            await pilot.click("#menu")
            await wait_for_screen(pilot, ConfirmQuitScreen)
            await pilot.click("#yes")
            await wait_for_screen(pilot, MenuScreen)

    async def test_back_to_menu_after_copying_keys_does_not_ask(self):
        with mock.patch("tui.copy_text"):
            async with PasswordApp().run_test(size=SIZE) as pilot:
                await self.show_generated_result(pilot)
                await pilot.click("#copy-keys")
                await pilot.click("#menu")
                await wait_for_screen(pilot, MenuScreen)

    async def test_back_to_menu_after_recovery_does_not_ask(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(ResultScreen("f8442cf378e8c06"))
            await pilot.pause()
            await pilot.click("#menu")
            await wait_for_screen(pilot, MenuScreen)

    async def test_ctrl_q_with_uncopied_keys_asks(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await self.show_generated_result(pilot)
            await pilot.press("ctrl+q")
            await pilot.pause()
            self.assertIsInstance(pilot.app.screen, ConfirmQuitScreen)
            await pilot.click("#yes")
            await pilot.pause()
        self.assertFalse(pilot.app.is_running)


def focused_id(pilot):
    return getattr(pilot.app.focused, "id", None)


class KeyboardNavigationTest(unittest.IsolatedAsyncioTestCase):
    async def test_confirm_box_left_right_move_between_buttons(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.push_screen(ConfirmQuitScreen())
            await pilot.pause()
            self.assertEqual(focused_id(pilot), "no")
            await pilot.press("right")
            self.assertEqual(focused_id(pilot), "yes")
            await pilot.press("left")
            self.assertEqual(focused_id(pilot), "no")

    async def test_result_up_down_move_between_buttons(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(
                ResultScreen("f8442cf378e8c06", format_keys("ab" * 32, 1000))
            )
            await pilot.pause()
            self.assertEqual(focused_id(pilot), "copy-password")
            await pilot.press("down")
            self.assertEqual(focused_id(pilot), "copy-keys")
            await pilot.press("down")
            self.assertEqual(focused_id(pilot), "menu")
            await pilot.press("up")
            self.assertEqual(focused_id(pilot), "copy-keys")

    async def test_result_escape_goes_to_menu(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(ResultScreen("f8442cf378e8c06"))
            await pilot.pause()
            await pilot.press("escape")
            await wait_for_screen(pilot, MenuScreen)

    async def test_result_escape_with_uncopied_keys_asks(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(
                ResultScreen("f8442cf378e8c06", format_keys("ab" * 32, 1000))
            )
            await pilot.pause()
            await pilot.press("escape")
            await wait_for_screen(pilot, ConfirmQuitScreen)

    async def test_result_q_quits(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(ResultScreen("f8442cf378e8c06"))
            await pilot.pause()
            await pilot.press("q")
            await pilot.pause()
        self.assertFalse(pilot.app.is_running)

    async def test_result_q_with_uncopied_keys_asks(self):
        async with PasswordApp().run_test(size=SIZE) as pilot:
            await pilot.app.switch_screen(
                ResultScreen("f8442cf378e8c06", format_keys("ab" * 32, 1000))
            )
            await pilot.pause()
            await pilot.press("q")
            await wait_for_screen(pilot, ConfirmQuitScreen)


if __name__ == "__main__":
    unittest.main()
