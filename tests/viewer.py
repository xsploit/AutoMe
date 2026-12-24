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
        assert page.locator('#steps button').count()==4
        expect(page.locator('#reason')).to_contain_text('1450/10010')
        for i in range(4):
            if i:
                draft=page.locator('#draft').text_content()
                page.locator('#forward').click()
                expect(page.locator('#input')).to_have_text('Prompt · '+draft)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if width==1000 and os.environ.get('AUTOME_FRAMES'):
                directory=Path(os.environ['AUTOME_FRAMES'])
                directory.mkdir(exist_ok=True,parents=True)
                page.set_viewport_size({'width':1040,'height':830})
                page.evaluate('window.scrollTo(0,0)')
                page.screenshot(path=str(directory/f'frame{i}.png'))
                page.set_viewport_size({'width':width,'height':690})
        expect(page.locator('#verdict')).to_have_text('COMPLETE')
        expect(page.locator('#reason')).to_contain_text('10010/10010')
        page.locator('#verified').click()
        assert page.locator('#steps button').count()==6
        for i in range(6):
            page.locator('#steps button').nth(i).click()
            assert page.locator('#count').inner_text()==f'TURN {i+1} / 6'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if i==2:assert page.locator('#verdict').inner_text()=='CONTINUE'
            if i==5:assert page.locator('#verdict').inner_text()=='STOP'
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
        page.evaluate("""() => {
          const check={passed:true,detail:'10010/10010 clock cases passed.'};
          Object.assign(fixture['1'],{standalone:true,route:'verify',project:{folder:'project-1'}});
          fixture['check-1']=check;
          Object.assign(fixture['2'],{standalone:true,route:'verify',check,source:'verification',verdict:{decision:'PASS',detail:'All cases pass'}});
          fixture.result={session:'demo',status:'COMPLETE',reason:'Verified'};
        }""")
        expect(page.locator('#verdict')).to_have_text('COMPLETE',timeout=6000)
        expect(page.locator('#reason')).to_contain_text('10010/10010')
        expect(page.locator('#reply')).to_have_text('PASS · All cases pass')
        page.evaluate("fixture.result.status='ERROR'")
        expect(page.locator('#handoff')).to_contain_text('Delivery unknown',timeout=6000)
        page.evaluate("fixture.result.failureStage='verification'")
        expect(page.locator('#handoff')).to_contain_text('No next turn',timeout=6000)
        page.locator('#back').click()
        expect(page.locator('#handoff')).to_contain_text('No draft sent')
        expect(page.locator('#reason')).to_contain_text('project-1')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('#home').click()
        assert page.locator('#origin').inner_text()=='RECORDED RUN'
        assert not external and not errors,(external,errors)
        print('PASS',width,'replay, steps, simulated folder updates, text-only display, no network')
        page.close()
    browser.close()
