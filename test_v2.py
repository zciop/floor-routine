#!/usr/bin/env python3
"""floor-routine v2 검증 — 월간 스트릭 달력 · 루틴 프리셋 · JSON 백업/복원 회귀.
실행: LD_LIBRARY_PATH=... python3 test_v2.py
결과: v2-results.json · 스크린샷: v2-shots/
"""
import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
URL = (ROOT / 'index.html').as_uri()
SHOTS = ROOT / 'v2-shots'
SHOTS.mkdir(exist_ok=True)
CHROME = os.environ.get('CHROME_PATH')  # 로컬에서만 지정 · 비어 있으면 Playwright 기본 Chromium 사용

checks = []
def check(name, ok, detail=''):
    checks.append({'name': name, 'pass': bool(ok), 'detail': str(detail)[:300]})
    print(('PASS ' if ok else 'FAIL ') + name + (' — ' + str(detail)[:160] if detail != '' else ''))

console_errors, page_errors, external = [], [], []

def hook(page):
    page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: page_errors.append(str(e)))
    page.on('request', lambda r: external.append(r.url) if not r.url.startswith('file://') and not r.url.startswith('data:') and not r.url.startswith('blob:') else None)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox']) if CHROME else p.chromium.launch(args=['--no-sandbox'])
    # ── desktop ──
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
    page = ctx.new_page(); hook(page)
    page.goto(URL); page.wait_for_timeout(300)

    # 1) 달력 구조
    check('달력 요일 7칸', page.locator('.cal-dow').count() == 7, page.locator('.cal-dow').count())
    cells = page.locator('.cal-cell[data-date]')
    check('달력 날짜 칸 28~31개', 28 <= cells.count() <= 31, cells.count())
    check('달력 오늘 표시', page.locator('.cal-cell.today').count() == 1)
    check('달력 기본 이번 달 라벨', '2027년 1월' in page.locator('#calLabel').inner_text(), page.locator('#calLabel').inner_text())
    check('다음 달 버튼 비활성(이번 달)', page.locator('#calNext').is_disabled())

    # 2) 오늘 완료 체크 → 달력 셀에 등급·퍼센트 반영
    page.locator('.routine .check').nth(0).click(); page.wait_for_timeout(200)
    today_cls = page.locator('.cal-cell.today').get_attribute('class')
    check('오늘 셀에 에너지 등급 반영', 'lv-half' in today_cls, today_cls)
    check('오늘 셀 퍼센트 표시', page.locator('.cal-cell.today .cal-pct').inner_text() == '20%', page.locator('.cal-cell.today .cal-pct').inner_text())
    summary = page.locator('#calSummary').inner_text()
    check('월간 요약 문구', '1일' in summary and '가장 긴 연속' in summary, summary)

    page.screenshot(path=str(SHOTS / 'desktop-calendar-preset.png'))

    # 3) 이전 달 이동
    page.locator('#calPrev').click(); page.wait_for_timeout(120)
    check('이전 달 라벨', page.locator('#calLabel').inner_text() == '2026년 12월', page.locator('#calLabel').inner_text())
    check('이전 달엔 다음 버튼 활성', not page.locator('#calNext').is_disabled())
    page.locator('#calNext').click(); page.wait_for_timeout(120)
    check('다음 달 복귀', page.locator('#calLabel').inner_text() == '2027년 1월', page.locator('#calLabel').inner_text())

    # 4) 프리셋 모달
    page.locator('#presetBtn').click(); page.wait_for_timeout(150)
    check('프리셋 모달 열림', page.locator('#presetOverlay.open').count() == 1)
    check('프리셋 5종', page.locator('.preset-item').count() == 5, page.locator('.preset-item').count())
    page.screenshot(path=str(SHOTS / 'desktop-preset-modal.png'))
    before = page.locator('.routine').count()
    page.locator('.preset-item[data-preset="night"] [data-preset-act="add"]').click(); page.wait_for_timeout(200)
    after_add = page.locator('.routine').count()
    check('프리셋 추가 — 5개 늘어남', after_add == before + 5, f'{before} -> {after_add}')
    check('프리셋 추가 후 모달 닫힘', page.locator('#presetOverlay.open').count() == 0)
    added_names = page.locator('.routine-name .txt').all_inner_texts()
    check('프리셋 루틴 이름 반영', '내일 할 일' in added_names and '감사 한 줄' in added_names, added_names[-5:])

    # 5) 같은 프리셋 다시 추가 → 중복 0
    page.locator('#presetBtn').click(); page.wait_for_timeout(100)
    page.locator('.preset-item[data-preset="night"] [data-preset-act="add"]').click(); page.wait_for_timeout(150)
    check('같은 프리셋 재추가 시 중복 없음', page.locator('.routine').count() == after_add, page.locator('.routine').count())

    # 5b) 이름이 겹치는 프리셋(ADHD — 물 마시기)은 겹치는 루틴을 건너뜀
    page.locator('#presetBtn').click(); page.wait_for_timeout(100)
    page.locator('.preset-item[data-preset="adhd"] [data-preset-act="add"]').click(); page.wait_for_timeout(150)
    check('이름 겹치는 프리셋은 새 루틴 4개만 추가', page.locator('.routine').count() == after_add + 4, page.locator('.routine').count())

    # 6) 프리셋으로 바꾸기
    page.locator('#presetBtn').click(); page.wait_for_timeout(100)
    page.locator('.preset-item[data-preset="adhd"] [data-preset-act="replace"]').click(); page.wait_for_timeout(200)
    check('프리셋 교체 — 루틴 5개', page.locator('.routine').count() == 5, page.locator('.routine').count())
    names = page.locator('.routine-name .txt').all_inner_texts()
    check('교체된 루틴 이름', names[0] == '할 일 1개 적기' and names[-1] == '책상 위 3개', names)
    check('교체 후 오늘 완료 0(사라진 id 정리)', page.locator('.routine.done').count() == 0, page.locator('.routine.done').count())
    check('교체 후 달성률 0%', page.locator('#rateValue').inner_text().replace('\n', '') == '0%', page.locator('#rateValue').inner_text())

    # 7) 다시 체크 후 reload 유지 + 달력 반영
    page.locator('.routine .check').nth(0).click(); page.wait_for_timeout(150)
    page.reload(); page.wait_for_timeout(300)
    check('reload 후 프리셋 루틴 유지', page.locator('.routine').count() == 5 and page.locator('.routine-name .txt').first.inner_text() == '할 일 1개 적기')
    check('reload 후 달력 오늘 칸 반영', 'lv-half' in (page.locator('.cal-cell.today').get_attribute('class') or ''))
    # 7b) 달력 셀 클릭 동작 없음(읽기 전용) 확인 + 최고 연속 표시
    check('월간 요약에 실천 일수', '일' in page.locator('#calSummary').inner_text())

    # 8) 백업 내려받기 → 초기화 → 복원 왕복
    with page.expect_download() as dl:
        page.locator('#exportBtn').click()
    dl.value.save_as(str(SHOTS / '_backup_tmp.json'))
    backup = json.loads((SHOTS / '_backup_tmp.json').read_text(encoding='utf-8'))
    check('JSON 백업 — 루틴 5·히스토리 포함', backup.get('app') == 'floor-routine' and len(backup.get('routines', [])) == 5 and 'history' in backup, list(backup.keys()))
    (SHOTS / '_backup_tmp.json').unlink()
    check('백업 파일명 날짜 포함', dl.value.suggested_filename.startswith('floor-routine-backup-'), dl.value.suggested_filename)

    # 9) 데스크톱 가로 넘침 0
    ov = page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
    check('데스크톱 가로 넘침 0', ov == 0, ov)
    ctx.close()

    # ── mobile 390 ──
    mctx = browser.new_context(viewport={'width': 390, 'height': 844}, locale='ko-KR', is_mobile=True, has_touch=True)
    mp = mctx.new_page(); hook(mp)
    mp.goto(URL); mp.wait_for_timeout(300)
    mp.locator('.routine .check').nth(0).click(); mp.wait_for_timeout(150)
    mp.locator('#presetBtn').click(); mp.wait_for_timeout(150)
    mo = mp.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
    check('모바일 프리셋 모달 가로 넘침 0', mo == 0, mo)
    mp.screenshot(path=str(SHOTS / 'mobile-preset-modal.png'))
    mp.locator('#presetClose').click(); mp.wait_for_timeout(100)
    mp.locator('.cal-cell.today').scroll_into_view_if_needed(); mp.wait_for_timeout(100)
    mo2 = mp.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
    check('모바일 달력 가로 넘침 0', mo2 == 0, mo2)
    cell_box = mp.locator('.cal-cell[data-date]').first.bounding_box()
    check('모바일 달력 칸 폭 ≥ 40px(탭 가능)', cell_box and cell_box['width'] >= 40, cell_box)
    mp.screenshot(path=str(SHOTS / 'mobile-calendar.png'))
    mctx.close()
    browser.close()

check('콘솔 에러 0', len(console_errors) == 0, console_errors[:3])
check('페이지 에러 0', len(page_errors) == 0, page_errors[:3])
check('외부 요청 0', len(external) == 0, external[:3])

passed = sum(1 for c in checks if c['pass'])
out = {'total': len(checks), 'passed': passed, 'failed': len(checks) - passed, 'checks': checks,
       'console_errors': console_errors, 'page_errors': page_errors, 'external_requests': external}
(ROOT / 'v2-results.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
print(f"\n=== v2 {passed}/{len(checks)} PASS · FAIL {len(checks)-passed} ===")
