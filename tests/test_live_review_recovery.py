"""First-time reviewer flow against an isolated, real registry service."""
import os

import pytest

from skillstore import package as pkg
from skillstore.server import add_token
from skillstore.store import LocalStore, make_actor


@pytest.mark.parametrize('width', [390, 1280])
def test_reviewer_auth_empty_queue_and_release_comparison(tmp_path, browser_server, reveal_sections, width):
    api = pytest.importorskip('playwright.sync_api')
    store = LocalStore.init(tmp_path / 'registry', ['reviewer'])
    token = add_token(store.root, 'reviewer')
    with browser_server(store.root) as url, api.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('SKILLSTORE_TEST_CHROMIUM'),
                                     chromium_sandbox=os.getenv('SKILLSTORE_TEST_CHROMIUM_SANDBOX') == '1')
        try:
            page = browser.new_page(viewport={'width': width, 'height': 844})
            page.set_default_timeout(5000)
            page.goto(url)
            page.get_by_label('Skillstore access token').fill('invalid-demo-token')
            page.get_by_role('button', name='Connect', exact=True).click()
            api.expect(page.locator('#status')).to_have_text('Access denied. Check your token and role.')
            page.get_by_label('Skillstore access token').fill(token)
            page.get_by_role('button', name='Connect', exact=True).click()
            api.expect(page.get_by_role('heading', name='No reviewed skills yet')).to_be_visible()
            reveal_sections(page)
            page.get_by_role('button', name='Catalog release review', exact=True).click()
            api.expect(page.locator('#status')).to_have_text('Nothing is waiting for review.')
            api.expect(page.get_by_text('No pending catalog releases.', exact=True)).to_be_visible()
            api.expect(page.get_by_text('No open proposals.', exact=True)).to_be_visible()
            api.expect(page.get_by_text('No pending agent submissions.', exact=True)).to_be_visible()
            query = page.get_by_label('Search review queue')
            query.fill('missing skill')
            api.expect(page.locator('#status')).to_have_text('0 matching review items.')
            api.expect(page.get_by_text('No catalog release matches this search.', exact=True)).to_be_visible()
            api.expect(page.get_by_text('No open proposal matches this search.', exact=True)).to_be_visible()
            api.expect(page.get_by_text('No agent submission matches this search.', exact=True)).to_be_visible()
            query.fill('   ')
            api.expect(page.locator('#status')).to_have_text('Nothing is waiting for review.')
            query.fill('')
            def bundle(text):
                body = f'---\nname: garden-notes\ndescription: Summarize field observations.\n---\n# Garden notes\n{text}\n'.encode()
                return pkg.pack({'SKILL.md': (body, False)})
            store.submit(bundle('Record a concise observation.'), '1.0.0', make_actor('author'))
            store.review('garden-notes', '1.0.0', 'approve', make_actor('reviewer'))
            store.submit(bundle('Record a concise observation and date.'), '1.1.0', make_actor('author'))
            page.get_by_role('button', name='Refresh queue').click()
            api.expect(page.locator('#status')).to_have_text('1 item waiting for review.')
            page.get_by_role('button', name='Open release review').click()
            detail = page.locator('#detail-content')
            release = detail.locator('[data-review-target="true"]')
            release.get_by_role('button', name='Compare to latest reviewed').click()
            api.expect(release.locator('pre')).to_contain_text('and date')
            release.locator('summary', has_text='Approve release').click()
            form = release.locator('details[open]')
            form.get_by_role('button', name='Approve release', exact=True).click()
            assert store.release('garden-notes', '1.1.0')['status'] == 'pending'
            form.get_by_label('Review note').fill('Compared the submitted instructions.')
            form.get_by_label('Confirm this registry change').check()
            if width == 390:
                def lose_decision_response(route):
                    if route.request.post_data_json.get('method') == 'review':
                        response = route.fetch()
                        assert response.ok
                        route.abort('failed')
                    else:
                        route.continue_()
                page.route('**/v1/browser/rpc', lose_decision_response)
            form.get_by_role('button', name='Approve release', exact=True).click()
            if width == 390:
                api.expect(page.locator('#detail-status')).to_have_text(
                    'Outcome unconfirmed. Close this review and refresh the relevant list to check the decision before trying again.')
                assert detail.evaluate('element => element.inert')
                page.unroute('**/v1/browser/rpc', lose_decision_response)
                page.get_by_role('button', name='Close', exact=True).click()
                page.get_by_role('button', name='Refresh queue').click()
                api.expect(page.get_by_role('heading', name='Catalog releases (0)')).to_be_visible()
                reveal_sections(page)
                page.locator('#tabs [data-section="catalog"]').click()
                page.get_by_role('button', name='View skill').click()
                assert not detail.evaluate('element => element.inert')
                api.expect(detail.get_by_role('heading', name='1.1.0 · reviewed')).to_be_visible()
            else:
                api.expect(page.locator('#status')).to_have_text('Registry updated.')
            assert store.release('garden-notes', '1.1.0')['status'] == 'reviewed'
        finally:
            browser.close()


def test_agent_review_response_loss_requires_reinspection(tmp_path, browser_server, reveal_sections):
    import base64
    from skillstore.remote import RemoteStore

    api = pytest.importorskip('playwright.sync_api')
    store = LocalStore.init(tmp_path / 'registry', ['reviewer'])
    reviewer = add_token(store.root, 'reviewer')
    author = add_token(store.root, 'garden-agent', 'agent')
    body = b'---\nname: garden-notes\ndescription: Record observations.\n---\n# Garden notes\nSummarize field observations.\n'
    archive = pkg.pack({'SKILL.md': (body, False)})
    with browser_server(store.root) as url:
        agent = RemoteStore(url, author)
        saved = agent._call('tracked_save', expected_revision=0, package_b64=base64.b64encode(archive).decode())
        ticket = agent._call('tracked_submit', name=saved['name'], revision=saved['revision'], version='1.0.0')
        with api.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('SKILLSTORE_TEST_CHROMIUM'),
                                         chromium_sandbox=os.getenv('SKILLSTORE_TEST_CHROMIUM_SANDBOX') == '1')
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(5000)
                page.goto(url)
                page.get_by_label('Skillstore access token').fill(reviewer)
                page.get_by_role('button', name='Connect', exact=True).click()
                reveal_sections(page)
                page.get_by_role('button', name='Catalog release review', exact=True).click()
                page.get_by_role('button', name='Open agent review', exact=True).click()
                detail = page.locator('#detail-content')
                detail.locator('summary', has_text='Reject submitted version').click()
                form = detail.locator('details[open]')
                form.get_by_label('Confirm this registry change').check()
                def lose_response(route):
                    if route.request.post_data_json.get('method') == 'tracked_decide':
                        assert route.fetch().ok
                        route.abort('failed')
                    else:
                        route.continue_()
                page.route('**/v1/browser/rpc', lose_response)
                form.get_by_role('button', name='Reject submitted version', exact=True).click()
                api.expect(page.locator('#detail-status')).to_have_text(
                    'Outcome unconfirmed. Close this review and refresh the relevant list to check the decision before trying again.')
                assert detail.evaluate('element => element.inert')
                assert RemoteStore(url, reviewer)._call('tracked_review_context', id=ticket['id'])['submission']['status'] == 'rejected'
                page.unroute('**/v1/browser/rpc', lose_response)
                page.get_by_role('button', name='Close', exact=True).click()
                page.get_by_role('button', name='Refresh queue').click()
                api.expect(page.get_by_role('heading', name='Agent submissions (0)')).to_be_visible()
            finally:
                browser.close()
