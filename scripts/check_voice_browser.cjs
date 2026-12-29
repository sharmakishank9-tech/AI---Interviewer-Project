// Chrome + Playwright integration check. Uses synthetic audio and a disposable interview.
const {chromium} = require('playwright');
const {spawn} = require('node:child_process');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

(async () => {
  const python = process.platform === 'win32' ? '.app-venv/Scripts/python.exe' : '.app-venv/bin/python';
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(),'cadence-qa-'));
  const marker = path.join(tmp,'done');
  const server = spawn(python, ['-B','-u','-c',`
from backend.live_interviewer import ThreadingHTTPServer, Store, handler_class
from pathlib import Path
import threading, tempfile, time, sys
with tempfile.TemporaryDirectory() as tmp:
    with ThreadingHTTPServer(('127.0.0.1',0),handler_class(Store(Path(tmp)/'test.db'))) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        print(server.server_port)
        marker = Path(sys.argv[1])
        deadline = time.monotonic() + 360
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(.2)
        server.shutdown()
` , marker], {stdio:['ignore','pipe','inherit'],windowsHide:true});
  let browser;
  try {
    const port = await new Promise((resolve,reject)=>{
      server.once('error',reject);
      server.stdout.once('data',data=>resolve(Number(String(data).trim())));
      server.once('exit',()=>reject(Error('Local interview server exited')));
    });
    const base = 'http://127.0.0.1:' + port;
    browser = await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--autoplay-policy=no-user-gesture-required']});
    const p = await browser.newPage({viewport:{width:1280,height:850}});
    p.setDefaultTimeout(60000);
    const errors=[], answers=[];
    let transcriptions=0;
    p.on('pageerror',error=>{ errors.push(error.message); console.error(error); });
    p.on('request',r=>{
      if (r.url().endsWith('/answer')) answers.push(r.postDataJSON().answer);
      if (r.url().endsWith('/transcribe')) transcriptions++;
    });
    const screenshots = path.join('reports', 'voice_checks');
    if (process.env.CADENCE_VOICE_SCREENSHOTS) fs.mkdirSync(screenshots, {recursive:true});
    const shot = name=>process.env.CADENCE_VOICE_SCREENSHOTS ?
      p.screenshot({path:path.join(screenshots,'voice-check-'+name+'.png')}) : Promise.resolve();
    await p.addInitScript(()=>{
      const ctx=new AudioContext();
      let dest;
      Object.defineProperty(navigator.mediaDevices,'enumerateDevices',{value:async()=>[
        {kind:'audioinput',deviceId:'fixture',label:'Synthetic microphone'}
      ]});
      Object.defineProperty(navigator.mediaDevices,'getUserMedia',{configurable:true,value:async opts=>{
        window.captureOptions=opts;
        await ctx.resume();
        dest=ctx.createMediaStreamDestination();
        window.micTrack=dest.stream.getAudioTracks()[0];
        return dest.stream;
      }});
      window.tone=()=>{
        const osc=ctx.createOscillator();
        osc.connect(dest);osc.start();osc.stop(ctx.currentTime+1);
      };
      window.feed=async text=>{
        const r=await fetch('/api/voice/speak',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
        const src=ctx.createBufferSource();
        src.buffer=await ctx.decodeAudioData(await r.arrayBuffer());
        src.connect(dest);
        await new Promise(resolve=>{src.onended=resolve;src.start()});
      };
    });
    await p.goto(base);
    await p.waitForSelector('#availability.online');
    await p.click('#preferences');
    assert.equal(await p.locator('#settings #voice-mode').count(),1);
    assert.equal(await p.locator('#settings #voice-pause').count(),0);
    assert.equal(await p.inputValue('#voice-mode'), 'quick');
    assert.ok(await p.isDisabled('#model'));
    await p.selectOption('#voice-mode', 'model');
    assert.equal(await p.inputValue('#model'), 'phi3:mini');
    await p.selectOption('#model', 'qwen3:0.6b');
    assert.match(await p.innerText('#model option:checked'), /Qwen3 0\.6B.*experimental/i);
    await p.selectOption('#model', 'phi3:mini');
    await p.selectOption('#voice-mode', 'quick');
    await shot('general');
    await p.click('#open-audio');
    await p.selectOption('#mic-input','fixture');
    await p.selectOption('#voice-speed','1.15');
    await p.selectOption('#captions','large');
    await p.check('#review-speech');
    await shot('settings');
    await p.click('#mic-run');
    await p.waitForFunction(()=>window.micTrack?.readyState==='live');
    await p.evaluate(()=>window.tone());
    await p.waitForFunction(()=>document.querySelector('#test-level').value>0,null,{timeout:4000});
    await p.waitForFunction(()=>document.querySelector('#test-status').textContent.includes('Sound detected'));
    await p.click('#mic-run');
    await p.waitForSelector('#mic-replay',{timeout:3000});
    const options=await p.evaluate(()=>window.captureOptions);
    assert.equal(options.audio.deviceId.exact,'fixture');
    assert.equal(await p.evaluate(()=>window.micTrack.readyState),'ended');
    await p.locator('#mic-replay').evaluate(a=>a.play());
    await p.waitForFunction(()=>document.querySelector('#mic-replay').currentTime>0,null,{timeout:4000});
    assert.equal(transcriptions,0);
    const previewStart = Date.now();
    await p.click('#voice-sample');
    await p.waitForFunction(()=>document.querySelector('#voice-sample').textContent.includes('Stop preview') ||
      /unavailable|could not/i.test(document.querySelector('#sample-status').textContent),null,{timeout:92000});
    assert.match(await p.innerText('#voice-sample'),/Stop preview/,await p.innerText('#sample-status'));
    console.log('PASS preview in', Date.now()-previewStart, 'ms');
    await p.click('#audio-settings .primary');
    await p.waitForFunction(()=>!document.querySelector('#mic-replay').getAttribute('src'));
    await p.click('#check-mic');
    await p.waitForFunction(()=>window.micTrack.readyState==='live');
    await p.keyboard.press('Escape');
    await p.waitForFunction(()=>window.micTrack.readyState==='ended');
    assert.equal(transcriptions,0);
    console.log('PASS device check, local replay, cancellation and interviewer preview');
    await p.reload();
    await p.waitForSelector('#availability.online');
    await p.click('#audio-config');
    assert.equal(await p.inputValue('#captions'),'large');
    assert.equal(await p.inputValue('#voice-speed'),'1.15');
    assert.ok(await p.isChecked('#review-speech'));
    await p.selectOption('#mic-input','fixture');
    await p.click('#audio-settings .primary');
    await p.fill('#role','Full-Stack Developer');
    for (const id of ['experience','target-level']) {
      assert.ok(await p.locator('#'+id).evaluate(input => input.validity.valueMissing));
    }
    await p.fill('#experience','3');
    await p.selectOption('#target-level','senior');
    await p.fill('#limit','4');
    for(const [id,text] of [['resume','I developed a reporting tool for our internal sales team.'],
                             ['description','Build reporting tools, write automated tests and document results.']]){
      await p.click('#edit-'+id);
      await p.fill('#'+id,text);
      await p.click('#save-doc');
      await p.waitForSelector('#editor',{state:'hidden'});
    }
    await p.click('#start');
    const phase = name=>p.waitForSelector('#stage[data-phase='+name+']');
    await phase('speaking');
    assert.equal(await p.evaluate(()=>window.micTrack.enabled),false);
    assert.deepEqual(await p.evaluate(()=>window.captureOptions),options);
    await phase('listening');
    const feed=text=>p.evaluate(s=>window.feed(s),text);
    const first=feed('I wrote a reporting tool in Python to process our daily sales figures. I also created automated tests and compared the output with the original reports to verify the results.');
    await p.waitForFunction(()=>/report|python|daily|sales/i.test(document.querySelector('#live-transcript').innerText));
    assert.equal(answers.length,0);
    await shot('captions');
    await first;
    await p.click('#voice-next');
    await phase('review');
    assert.equal(answers.length,0);
    assert.match(await p.inputValue('#answer'),/results|reports/i);
    await p.fill('#answer','I wrote a Python reporting tool and verified the results.');
    await p.click('#audio-config');
    await p.uncheck('#review-speech');
    await p.selectOption('#captions','off');
    assert.ok(await p.isDisabled('#mic-run'));
    await p.click('#audio-settings .primary');
    await p.click('#send');
    await phase('listening');
    assert.equal(answers.length,1);
    assert.ok(await p.locator('#caption-copy').isHidden());
    assert.ok(await p.isVisible('#voice-next'));
    const before=transcriptions;
    await feed('I asked a colleague to review the test results with me.');
    await p.waitForFunction(()=>document.querySelectorAll('#messages .user').length===2);
    await phase('listening');
    assert.equal(transcriptions,before+1);
    assert.equal(answers.length,2);
    console.log('PASS live draft, manual Next, correction and automatic turn with captions off');
    await p.setViewportSize({width:390,height:844});
    await p.click('#audio-config');
    await p.selectOption('#captions','standard');
    await p.locator('#audio-settings .primary').scrollIntoViewIfNeeded();
    assert.ok(await p.locator('#audio-settings .voice-notice button').isVisible());
    await shot('mobile');
    await p.click('#audio-settings .primary');
    await feed('I would first check the logs and reproduce the problem on a smaller example.');
    await p.waitForFunction(()=>document.querySelectorAll('#messages .user').length===3);
    await phase('listening');
    await feed('I want to work on reliable software and learn from my team.');
    await phase('completed');
    assert.equal(answers.length,4);
    assert.equal(await p.evaluate(()=>window.micTrack.readyState),'ended');
    await p.click('#review-interview');
    await p.waitForFunction(() => document.querySelector('#review-body').innerText.includes('Senior target'));
    await p.click('#debrief [data-close]');
    await p.click('#another');
    await p.click('#check-mic');
    await p.waitForFunction(()=>window.micTrack.readyState==='live');
    await p.waitForFunction(()=>window.micTrack.readyState==='ended',null,{timeout:12000});
    assert.match(await p.innerText('#test-status'),/No clear signal/);
    assert.ok(await p.locator('#mic-replay').isHidden());
    await p.click('#audio-settings .primary');
    await p.evaluate(()=>{
      Object.defineProperty(navigator.mediaDevices,'getUserMedia',
        {value:async()=>{throw new DOMException('Denied','NotAllowedError')}});
    });
    await p.click('#check-mic');
    await p.waitForFunction(()=>document.querySelector('#test-status').textContent.includes('blocked'));
    await p.click('#audio-settings .primary');
    assert.ok(await p.isEnabled('#start'));
    assert.deepEqual(errors,[]);
    console.log('PASS four voice answers, mobile playback, completion, silence and permission denial');
  } finally {
    if (browser) await browser.close();
    fs.writeFileSync(marker,'');
    if (server.exitCode == null) await new Promise(resolve=>server.once('exit',resolve));
    fs.unlinkSync(marker);
    fs.rmdirSync(tmp);
  }
})().catch(e=>{console.error(e);process.exitCode=1});
