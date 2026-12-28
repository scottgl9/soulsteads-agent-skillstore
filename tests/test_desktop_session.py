"""Desktop-only selector persistence, with real cookie-backed sessions."""
import os
import pytest

from skillstore.server import add_token, revoke_tokens
from skillstore.store import LocalStore

MARKER = ' SoulsteadsDesktop/skillstore'
KEY = 'skillstore-session-selector'


def options():
    return {'executable_path': os.getenv('SKILLSTORE_TEST_CHROMIUM'),
            'chromium_sandbox': os.getenv('SKILLSTORE_TEST_CHROMIUM_SANDBOX') == '1'}


def connect(page, token):
    page.get_by_label('Skillstore access token').fill(token)
    page.get_by_role('button', name='Connect', exact=True).click()
    page.get_by_role('button', name='Disconnect', exact=True).wait_for()


def test_desktop_selector_survives_profile_relaunch_and_revocation(tmp_path, browser_server):
    api = pytest.importorskip('playwright.sync_api')
    store = LocalStore.init(tmp_path / 'registry', ['reviewer'])
    token = add_token(store.root, 'reviewer')
    profile = tmp_path / 'desktop-profile'
    with browser_server(store.root) as url, api.sync_playwright() as pw:
        def launch():
            return pw.chromium.launch_persistent_context(str(profile), user_agent='FixtureBrowser/1.0' + MARKER, **options())
        context = launch()
        try:
            page = context.pages[0]; page.goto(url); connect(page, token)
            checks = page.evaluate('''({key, token}) => ({
                selector: /^[A-Za-z0-9_-]{32}$/.test(localStorage.getItem(key)),
                pinned: sessionStorage.getItem(key) === localStorage.getItem(key),
                noToken: !(JSON.stringify(localStorage) + JSON.stringify(sessionStorage)).includes(token),
            })''', {'key': KEY, 'token': token})
            assert all(checks.values())
            assert page.evaluate('document.cookie') == ''
            assert any(cookie['httpOnly'] for cookie in context.cookies())
            # An existing desktop tab from before this change keeps its live
            # selector during an update and migrates it on its next reload.
            page.evaluate('key => { sessionStorage.setItem(key, localStorage.getItem(key)); localStorage.removeItem(key); }', KEY)
            page.reload()
            api.expect(page.get_by_role('button', name='Disconnect', exact=True)).to_be_visible()
            assert page.evaluate('key => localStorage.getItem(key) !== null && sessionStorage.getItem(key) === localStorage.getItem(key)', KEY)
        finally:
            context.close()
        context = launch()
        try:
            page = context.pages[0]; page.goto(url)
            api.expect(page.get_by_role('button', name='Disconnect', exact=True)).to_be_visible()
            assert revoke_tokens(store.root, 'reviewer') == 1
            page.reload()
            api.expect(page.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            assert page.evaluate('key => localStorage.getItem(key)', KEY) is None
            fresh = add_token(store.root, 'reviewer')
            connect(page, fresh)
            context.clear_cookies()
            page.reload()
            api.expect(page.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            assert page.evaluate('key => localStorage.getItem(key)', KEY) is None
            connect(page, fresh)
            with browser_server(store.root) as other_url:
                other = context.new_page(); other.goto(other_url)
                api.expect(other.get_by_role('button', name='Connect', exact=True)).to_be_visible()
                assert other.evaluate('key => localStorage.getItem(key)', KEY) is None
                other.close()
            page.get_by_role('button', name='Disconnect', exact=True).click()
            api.expect(page.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            assert page.evaluate('key => localStorage.getItem(key)', KEY) is None
        finally:
            context.close()
        context = launch()
        try:
            page = context.pages[0]; page.goto(url)
            api.expect(page.get_by_role('button', name='Connect', exact=True)).to_be_visible()
        finally:
            context.close()


@pytest.mark.parametrize('suffix,host', [('', '127.0.0.1'), (' SoulsteadsDesktop/router', '127.0.0.1'),
                                       (MARKER + '-extra', '127.0.0.1'), (MARKER, 'localhost')])
def test_non_desktop_tabs_remain_session_only(tmp_path, browser_server, suffix, host):
    api = pytest.importorskip('playwright.sync_api')
    store = LocalStore.init(tmp_path / 'registry', ['reviewer'])
    token = add_token(store.root, 'reviewer')
    with browser_server(store.root) as url, api.sync_playwright() as pw:
        browser = pw.chromium.launch(**options())
        try:
            context = browser.new_context(user_agent='FixtureBrowser/1.0' + suffix)
            page = context.new_page(); page.goto(url.replace('127.0.0.1', host)); connect(page, token)
            assert page.evaluate('key => localStorage.getItem(key)', KEY) is None
            assert len(page.evaluate('key => sessionStorage.getItem(key)', KEY)) == 32
            second = context.new_page(); second.goto(url.replace('127.0.0.1', host))
            api.expect(second.get_by_role('button', name='Connect', exact=True)).to_be_visible()
        finally:
            browser.close()


def test_stale_desktop_windows_do_not_adopt_or_clear_new_sign_in(tmp_path, browser_server):
    api = pytest.importorskip('playwright.sync_api')
    store = LocalStore.init(tmp_path / 'registry', ['reviewer'])
    first_token = add_token(store.root, 'reviewer')
    second_token = add_token(store.root, 'reviewer')
    with browser_server(store.root) as url, api.sync_playwright() as pw:
        browser = pw.chromium.launch(**options())
        try:
            context = browser.new_context(user_agent='FixtureBrowser/1.0' + MARKER)
            signed_out = context.new_page(); signed_out.goto(url)
            api.expect(signed_out.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            old = context.new_page(); old.goto(url); connect(old, first_token)
            replacement = context.new_page(); replacement.goto(url)
            api.expect(replacement.get_by_role('button', name='Disconnect', exact=True)).to_be_visible()
            replacement.get_by_role('button', name='Disconnect', exact=True).click()
            api.expect(replacement.get_by_role('button', name='Connect', exact=True)).to_be_enabled()
            connect(replacement, second_token)
            assert replacement.evaluate('key => localStorage.getItem(key) === sessionStorage.getItem(key)', KEY)
            old.reload()
            api.expect(old.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            assert replacement.evaluate('key => localStorage.getItem(key) === sessionStorage.getItem(key)', KEY)
            signed_out.reload()
            api.expect(signed_out.get_by_role('button', name='Connect', exact=True)).to_be_visible()
            fresh = context.new_page(); fresh.goto(url)
            api.expect(fresh.get_by_role('button', name='Disconnect', exact=True)).to_be_visible()
        finally:
            browser.close()
