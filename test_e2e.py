import json, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
URL = (ROOT / 'index.html').as_uri()
SHOTS = Path(os.environ.get('FLOOR_ROUTINE_SHOTS_DIR', str(ROOT / 'e2e-shots')))
SHOTS.mkdir(parents=True, exist_ok=True)

results = {}
errors = []
external = []
console_errors = []

with sync_playwright() as p:
    browser = p.chromium.launch(args=['--no-sandbox'])
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
    page = ctx.new_page()
    page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: external.append(r.url) if not r.url.startswith('file://') and not r.url.startswith('data:') and not r.url.startswith('blob:') else None)

    page.goto(URL)
    page.wait_for_timeout(300)

    # 1. initial state
    n = page.locator('.routine').count()
    results['initial_routines'] = n
    results['initial_energy'] = page.evaluate("document.body.dataset.energy")
    results['initial_action_r1'] = page.locator('.routine').nth(0).locator('.routine-action').inner_text()
    results['heat_cells'] = page.locator('.heat-cell').count()
    results['heat_days'] = page.locator('.heat-day').count()

    # screenshot desktop (default half state, after checking a couple for a fuller picture? keep initial clean first)
    page.screenshot(path=str(SHOTS / 'desktop-initial.png'))

    # 2. switch to min
    page.click('.energy-btn[data-level="min"]')
    page.wait_for_timeout(150)
    results['min_energy'] = page.evaluate("document.body.dataset.energy")
    results['min_action_r1'] = page.locator('.routine').nth(0).locator('.routine-action').inner_text()
    results['min_action_r3'] = page.locator('.routine').nth(2).locator('.routine-action').inner_text()
    results['min_nudge'] = page.locator('#nudgeText').inner_text()
    page.click('.energy-btn[data-level="full"]')
    page.wait_for_timeout(100)
    results['full_action_r1'] = page.locator('.routine').nth(0).locator('.routine-action').inner_text()
    page.click('.energy-btn[data-level="min"]')
    page.wait_for_timeout(100)

    # 3. check first routine
    page.locator('.routine .check').nth(0).click()
    page.wait_for_timeout(200)
    results['rate_after_1'] = page.locator('#rateValue').inner_text()
    results['streak_after_1'] = page.locator('#streakValue').inner_text()
    results['count_after_1'] = page.locator('#countLabel').inner_text()
    results['bar_width'] = page.evaluate("document.getElementById('barFill').style.width")
    results['done_class'] = page.locator('.routine').nth(0).get_attribute('class')

    # 4. add routine
    page.click('#addBtn')
    page.wait_for_timeout(100)
    results['modal_open'] = page.locator('#overlay').get_attribute('class')
    page.fill('#fName', '산책')
    page.fill('#fFull', '산책 40분')
    page.fill('#fHalf', '동네 한 바퀴')
    page.fill('#fMin', '현관문 열고 밖 보기')
    page.click('#saveBtn')
    page.wait_for_timeout(200)
    results['routines_after_add'] = page.locator('.routine').count()
    results['new_routine_action'] = page.locator('.routine').nth(5).locator('.routine-action').inner_text()

    # check the new one too
    page.locator('.routine .check').nth(5).click()
    page.wait_for_timeout(150)
    results['rate_after_2'] = page.locator('#rateValue').inner_text()

    # 5. edit routine (second one)
    page.locator('.routine').nth(1).locator('.icon-btn').nth(0).click()
    page.wait_for_timeout(100)
    page.fill('#fMin', '책 1쪽')
    page.click('#saveBtn')
    page.wait_for_timeout(150)
    results['edited_min_text'] = page.locator('.routine').nth(1).locator('.routine-action').inner_text()

    # 6. reload persistence
    page.reload()
    page.wait_for_timeout(300)
    results['reload_routines'] = page.locator('.routine').count()
    results['reload_energy'] = page.evaluate("document.body.dataset.energy")
    results['reload_rate'] = page.locator('#rateValue').inner_text()
    results['reload_done_count'] = page.locator('.routine.done').count()
    results['reload_r1_done'] = 'done' in (page.locator('.routine').nth(0).get_attribute('class') or '')

    # 7. export download
    with page.expect_download() as dl:
        page.click('#exportBtn')
    d = dl.value
    path = d.path()
    data = json.loads(Path(path).read_text())
    results['export_filename'] = d.suggested_filename
    results['export_routines'] = len(data.get('routines', []))
    results['export_today'] = data['history'].get(__import__('datetime').date.today().isoformat(), {})

    # 8. delete routine via confirm dialog
    page.on('dialog', lambda dlg: dlg.accept())
    page.locator('.routine').nth(5).locator('.icon-btn').nth(1).click()
    page.wait_for_timeout(200)
    results['routines_after_delete'] = page.locator('.routine').count()
    results['rate_after_delete'] = page.locator('#rateValue').inner_text()

    # 9. import: delete all? Simpler: verify import restores exported data via set_input_files
    tmp = SHOTS / 'floor-routine-export.json'
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    page.set_input_files('#importFile', str(tmp))
    page.wait_for_timeout(300)
    results['routines_after_import'] = page.locator('.routine').count()
    results['rate_after_import'] = page.locator('#rateValue').inner_text()

    # final desktop screenshot (with some completion, min mode restored after import)
    page.click('.energy-btn[data-level="half"]')
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / 'desktop.png'))

    # mobile
    m = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='ko-KR')
    mp = m.new_page()
    mp.on('console', lambda msg: console_errors.append('mobile:' + msg.text) if msg.type == 'error' else None)
    mp.on('pageerror', lambda e: errors.append('mobile:' + str(e)))
    mp.goto(URL)
    mp.wait_for_timeout(300)
    mp.locator('.routine .check').nth(0).click()
    mp.locator('.routine .check').nth(1).click()
    mp.wait_for_timeout(200)
    # horizontal overflow check
    results['mobile_overflow'] = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    results['desktop_overflow'] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    mp.screenshot(path=str(SHOTS / 'mobile.png'))
    mp.screenshot(path=str(SHOTS / 'mobile-full.png'), full_page=True)
    mp.click('.energy-btn[data-level="min"]')
    mp.wait_for_timeout(150)
    mp.screenshot(path=str(SHOTS / 'mobile-min.png'))

    browser.close()

results['console_errors'] = console_errors
results['page_errors'] = errors
results['external_requests'] = external
print(json.dumps(results, ensure_ascii=False, indent=2))
ok = (not console_errors and not errors and not external
      and results['initial_routines'] == 5 and results['heat_days'] == 7
      and results['min_action_r1'] == '기지개 1분' and results['full_action_r1'] == '운동 40분'
      and results['rate_after_1'].startswith('20') and results['streak_after_1'].startswith('1')
      and results['routines_after_add'] == 6 and results['reload_energy'] == 'min'
      and results['reload_done_count'] == 2 and results['routines_after_delete'] == 5
      and results['routines_after_import'] == 6 and results['mobile_overflow'] <= 0)
(SHOTS / 'e2e-result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
print('ALL_OK' if ok else 'CHECK_FAILED')
sys.exit(0 if ok else 1)
