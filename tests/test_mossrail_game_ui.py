"""Build the genuine game UI and exercise the exported offline Chromium runtime."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / 'fixtures/game-ui/hud.json'


def widget(page, id_):
    return page.locator(f'[data-mrui-id="{id_}"]')


class GameUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='mr-game-ui-')
        cls.addClassCleanup(cls.tmp.cleanup)
        path = Path(cls.tmp.name) / 'game.html'
        run = subprocess.run([ROOT / 'mossrail', '--workspace', ROOT, 'game-ui', 'render',
                              '--scene', SCENE.relative_to(ROOT)], capture_output=True, timeout=30)
        if run.returncode or run.stderr:
            raise AssertionError((run.returncode, run.stdout, run.stderr))
        if not run.stdout.startswith(b'<!'):
            raise AssertionError('The CLI did not return standalone HTML')
        path.write_bytes(run.stdout)
        cls.url = path.as_uri()
        executable = os.environ.get('CHROMIUM')
        if not executable:
            wrapper = Path('/tmp/mossrail-select-chromium')
            executable = str(wrapper) if wrapper.is_file() else shutil.which('chromium')
        if not executable:
            raise AssertionError('Set CHROMIUM to a real local executable')
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(executable_path=executable, headless=True,
                                                     args=['--no-sandbox', '--disable-dev-shm-usage'])
        cls.addClassCleanup(cls.browser.close)

    @contextmanager
    def load(self, *, mobile=False, viewport=None, init=None, reduced_motion=None):
        size = viewport or ({'width': 360, 'height': 800} if mobile else {'width': 1140, 'height': 800})
        context = self.browser.new_context(viewport=size, offline=True, has_touch=mobile, is_mobile=mobile,
                                           reduced_motion=reduced_motion)
        errors, network = [], []
        try:
            if init:
                context.add_init_script(init)
            page = context.new_page()
            page.set_default_timeout(6000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: network.append(request.url)
                    if request.url.startswith(('https://', 'http://')) else None)
            page.goto(self.url, wait_until='load', timeout=20000)
            yield page
            self.assertEqual(errors, [])
            self.assertEqual(network, [])
        finally:
            context.close()


    def test_desktop_modal_keyboard_trap_and_focus_return(self):
        with self.load() as page:
            opener = widget(page, 'open-map')
            dialog = widget(page, 'journal-modal')
            closer = dialog.get_by_role('button', name='Fechar', exact=True)
            opener.wait_for(state='visible')
            self.assertFalse(dialog.is_visible())
            opener.focus()
            page.keyboard.press('Enter')
            dialog.wait_for(state='visible')
            self.assertTrue(page.evaluate("""document.querySelector('[data-mrui-id="journal-modal"]').contains(document.activeElement)"""))
            for chord in (['Tab'] * 6 + ['Shift+Tab'] * 6):
                page.keyboard.press(chord)
                self.assertTrue(page.evaluate("""document.querySelector('[data-mrui-id="journal-modal"]').contains(document.activeElement)"""))
            page.keyboard.press('Escape')
            dialog.wait_for(state='hidden')
            self.assertEqual(page.evaluate("document.activeElement.closest('[data-mrui-id]')?.dataset.mruiId"), 'open-map')
            opener.click()
            closer.click()
            dialog.wait_for(state='hidden')
            self.assertEqual(page.evaluate("document.activeElement.closest('[data-mrui-id]')?.dataset.mruiId"), 'open-map')

    def test_mobile_tap_opens_and_closes_without_document_overflow(self):
        with self.load(mobile=True, reduced_motion='reduce') as page:
            opener = widget(page, 'open-map')
            dialog = widget(page, 'journal-modal')
            self.assertEqual(page.evaluate('innerWidth'), 360)
            self.assertTrue(page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"))
            self.assertIn('Patrulha do cais', widget(page, 'quest-label').inner_text())
            page.locator('[data-mrui-safe]').evaluate(
                "node => node.style.setProperty('--mrui-safe-top', '24px')")
            surface = page.evaluate('window.mossrailGameUI.inspect()')
            self.assertEqual(surface['safe']['top'], 24)
            self.assertTrue(surface['reducedMotion'])
            opener.tap()
            dialog.wait_for(state='visible')
            bounds = dialog.bounding_box()
            self.assertIsNotNone(bounds)
            self.assertGreaterEqual(bounds['x'], -.5)
            self.assertLessEqual(bounds['x'] + bounds['width'], 360.5)
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            dialog.get_by_role('button', name='Fechar', exact=True).tap()
            dialog.wait_for(state='hidden')
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))


    def test_tabs_and_virtualized_routes_via_scroll_and_keyboard(self):
        with self.load() as page:
            widget(page, 'open-map').click()
            rows = widget(page, 'routes-list')
            first = page.get_by_text('Rota 01 · Verificação do cais', exact=True)
            last = page.get_by_text('Rota 50 · Verificação do farol', exact=True)
            first.wait_for(state='visible')
            self.assertLessEqual(rows.locator('li').count(), 16)
            self.assertEqual(first.get_attribute('aria-setsize'), '50')
            self.assertEqual(last.count(), 0)
            last_selector = 'Rota 50 · Verificação do farol'
            viewport = rows.evaluate_handle("""node => [node, ...node.querySelectorAll('*')]
                   .find(el => el.scrollHeight > el.clientHeight + 80 &&
                        /auto|scroll/.test(getComputedStyle(el).overflowY))""")
            self.assertTrue(viewport.evaluate('node => !!node'))
            viewport.evaluate('el => { el.scrollTop = el.scrollHeight; }')
            page.get_by_text(last_selector, exact=True).wait_for(state='visible')
            self.assertEqual(last.get_attribute('aria-posinset'), '50')
            self.assertEqual(first.count(), 0)
            routes = page.get_by_role('tab', name='Rotas')
            options = page.get_by_role('tab', name='Opções')
            routes.focus()
            page.keyboard.press('ArrowRight')
            self.assertEqual(options.get_attribute('aria-selected'), 'true')
            slider = page.get_by_role('slider', name='Brilho da interface')
            slider.wait_for(state='visible')
            before = int(slider.input_value())
            slider.focus()
            page.keyboard.press('ArrowRight')
            self.assertGreater(int(slider.input_value()), before)

    def test_standard_controller_buttons_emulated_in_real_chromium(self):
        gamepad = """() => {
          window.testPadIndex = -1;
          const buttons = () => Array.from({length: 16}, (_, i) => ({
            pressed: i === window.testPadIndex, touched: i === window.testPadIndex,
            value: Number(i === window.testPadIndex)
          }));
          Object.defineProperty(navigator, 'getGamepads', { configurable:true,
            value:() => [{index:0,id:'Virtual standard gamepad',mapping:'standard',connected:true,
                          axes:[0,0,0,0],buttons:buttons(),timestamp:performance.now()}] });
        }"""
        with self.load(init=f'({gamepad})();') as page:
            opener = widget(page, 'open-map')
            opener.focus()
            page.evaluate('window.testPadIndex = 0')
            widget(page, 'journal-modal').wait_for(state='visible')
            page.evaluate('window.testPadIndex = -1')
            page.evaluate('new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')
            page.get_by_role('tab', name='Rotas').focus()
            page.evaluate('window.testPadIndex = 15')
            expect(page.get_by_role('tab', name='Opções')).to_have_attribute('aria-selected', 'true')
            expect(page.get_by_role('tab', name='Opções')).to_be_focused()
            page.evaluate('window.testPadIndex = -1')
            page.evaluate('new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')
            page.evaluate('window.testPadIndex = 1')
            widget(page, 'journal-modal').wait_for(state='hidden')


    def test_real_pointer_and_keyboard_drop_reports_authored_ids(self):
        with self.load() as page:
            widget(page, 'open-map').click()
            page.get_by_role('tab', name='Opções').click()
            source = widget(page, 'route-marker')
            target = widget(page, 'route-drop')
            page.evaluate("""() => {
                 window.fixtureDrops = [];
                 document.addEventListener('mossrail-action', e => {
                   if (e.detail.value?.drop) window.fixtureDrops.push(e.detail);
                 });
            }""")
            source.drag_to(target)
            self.assertEqual(page.evaluate('window.fixtureDrops'),
                             [{'id': 'route-marker', 'value': {'drop': 'route-drop'}}])
            source.focus()
            page.keyboard.press('Space')
            self.assertEqual(source.get_attribute('data-ui-grabbed'), 'true')
            target.focus()
            page.keyboard.press('Enter')
            self.assertIsNone(source.get_attribute('data-ui-grabbed'))
            self.assertEqual(page.evaluate('window.fixtureDrops'),
                             [{'id': 'route-marker', 'value': {'drop': 'route-drop'}}] * 2)


    def test_diegetic_projection_and_actual_bitmap_and_sdf_pixels(self):
        with self.load() as page:
            page.locator('canvas[data-mrui-id="font-bitmap"][data-atlas-ready="true"]').wait_for()
            page.locator('canvas[data-mrui-id="font-sdf"][data-atlas-ready="true"]').wait_for()
            marker = widget(page, 'world-marker')
            self.assertEqual(marker.inner_text(), 'Farol')
            self.assertTrue(widget(page, 'world-behind').evaluate("e => e.hasAttribute('data-mrui-culled')"))
            self.assertFalse(widget(page, 'world-behind').is_visible())
            for width in (1140, 680):
                page.set_viewport_size({'width': width, 'height': 800})
                page.evaluate('new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')
                measured = marker.evaluate("""node => {
                     const surface = node.closest('[data-mrui-surface]');
                     return [parseFloat(node.style.left) / surface.clientWidth,
                             parseFloat(node.style.top) / surface.clientHeight];
                }""")
                self.assertEqual(measured, [.75, .5])

            def canvas(id_):
                return widget(page, id_).evaluate("""node => ({
                   size: [node.width, node.height],
                   alpha: Array.from(node.getContext('2d').getImageData(0,0,node.width,node.height).data)
                               .filter((_, i) => i % 4 === 3)
                })""")

            bitmap, sdf = canvas('font-bitmap'), canvas('font-sdf')
            self.assertEqual(bitmap['size'], [48, 52])
            self.assertEqual(sdf['size'], [48, 52])
            declared = ROOT / 'fixtures/workshop/letras.png'
            with Image.open(declared) as source:
                original = source.convert('RGBA').getchannel('A')
                oracle = Image.new('L', (48, 52))
                for x, output_x in [(45, 8), (20, 24)]:
                    glyph = original.crop((x, 0, x+3, 8)).resize((12, 32), Image.Resampling.NEAREST)
                    oracle.paste(glyph, (output_x, 8))
            self.assertEqual(bitmap['alpha'], list(oracle.tobytes()))
            self.assertTrue(any(0 < a < 255 for a in sdf['alpha']))
            self.assertTrue(any(a == 255 for a in sdf['alpha']))
            self.assertNotEqual(sdf['alpha'], bitmap['alpha'])


if __name__ == '__main__':
    unittest.main()
