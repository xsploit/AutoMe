"""Offline browser checks. Install playwright and Edge. Set AUTOME_FRAMES to save demo frames."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    for width in [375, 1000]:
        page = browser.new_page(viewport={"width":width, "height":690})
        errors, external = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda r: external.append(r.url) if not r.url.startswith('file:') else None)
        page.goto((root/'AutoMe.html').as_uri())
        assert page.locator('#steps button').count()==6
        for i in range(6):
            page.locator('#steps button').nth(i).click()
            assert page.locator('#count').inner_text()==f'TURN {i+1} / 6'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if i==2:assert page.locator('#verdict').inner_text()=='CONTINUE'
            if i==5:assert page.locator('#verdict').inner_text()=='STOP'
            if width==1000 and os.environ.get('AUTOME_FRAMES'):
                directory=Path(os.environ['AUTOME_FRAMES'])
                directory.mkdir(exist_ok=True,parents=True)
                page.screenshot(path=str(directory/f'frame{i}.png'))
        page.locator('#play').click()
        assert page.locator('#count').inner_text()=='TURN 1 / 6'
        page.locator('#play').click()
        assert page.locator('#play').inner_text()=='Play'
        page.locator('#solo').click()
        assert page.locator('#steps button').count()==3
        page.locator('#forward').click()
        assert 'project-2' in page.locator('#reason').inner_text()
        assert page.locator('#who').inner_text()=='Claude'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('#solo').click()
        page.evaluate("""() => {
          window.fixture = {'1':{id:'demo',turn:1,provider:'Claude',prompt:'Sample',answer:'<img onerror=alert(1)>',event:{suggestion:'Next?'}}};
          window.showDirectoryPicker=async()=>({getFileHandle:async name=>{
            const row=fixture[name.split('.')[0]];
            if(!row)throw new DOMException('missing','NotFoundError');
            return {getFile:async()=>new File([JSON.stringify(row)],name)};
          }});
        }""")
        page.locator('#watch').click()
        expect(page.locator('#origin')).to_have_text('Local run')
        assert page.locator('#reply img').count()==0 and '<img' in page.locator('#reply').inner_text()
        page.evaluate("fixture['2']={id:'demo',turn:2,provider:'Codex',prompt:'Next?',answer:'Reviewed'}")
        expect(page.locator('#reply')).to_have_text('Reviewed', timeout=6000)
        page.locator('#home').click()
        assert page.locator('#origin').inner_text()=='SAMPLE REPLAY'
        assert not external and not errors,(external,errors)
        print('PASS',width,'replay, steps, simulated folder updates, text-only display, no network')
        page.close()
    browser.close()
