// node render.mjs            -> out/video.mp4     (4 Prozesse parallel)
// node render.mjs 1.5 20 ... -> out/still-*.png   (Einzelbilder zur Kontrolle)
import {createRequire} from 'module'; import http from 'http'; import fs from 'fs'; import path from 'path'; import {spawn, execFileSync} from 'child_process'; import {once} from 'events';
const {chromium} = createRequire(import.meta.url)('playwright'), dir = import.meta.dirname, root = path.resolve(dir, '../..'), FPS = 30, N = 4;
const mime = {'.html':'text/html','.js':'text/javascript','.json':'application/json','.woff2':'font/woff2','.png':'image/png','.wav':'audio/wav'};
const srv = http.createServer((q, s) => { const f = path.join(root, decodeURIComponent(new URL(q.url, 'http://x').pathname)); if (!f.startsWith(root) || !fs.existsSync(f)) { s.writeHead(404); return s.end(); } s.writeHead(200, {'content-type': mime[path.extname(f)] || 'application/octet-stream'}); fs.createReadStream(f).pipe(s); }).listen(0, '127.0.0.1'); await once(srv, 'listening');
const open = async () => { const b = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']}); const p = await b.newPage({viewport: {width: 1080, height: 1920}}); p.on('pageerror', e => console.error('Seite:', e.message)); await p.goto(`http://127.0.0.1:${srv.address().port}/video/viral-format/index.html`); await p.waitForFunction('window.ready', null, {timeout: 60000}); return [b, p]; };
const times = process.argv.slice(2).map(Number), out = f => path.join(dir, 'out', f);
if (times.length) { const [b, p] = await open(); for (const t of times) { const a = Date.now(); await p.evaluate(t => seek(t), t); await p.screenshot({path: out(`still-${t}.png`)}); console.log(t, Date.now()-a, 'ms'); } await b.close(); }
else {
  const T = JSON.parse(fs.readFileSync(out('timing.json'))).dauer, F = Math.round(T*FPS), start = Date.now(); let next = 0, done = 0; const CH = 90, parts = Math.ceil(F/CH);
  await Promise.all(Array.from({length: N}, async () => { const [b, p] = await open(); let c;
    while ((c = next++) < parts) { const ff = spawn('ffmpeg', ['-v','error','-y','-f','image2pipe','-framerate',FPS,'-c:v','mjpeg','-i','-','-c:v','libx264','-preset','fast','-threads','1','-crf','18','-pix_fmt','yuv420p',out(`part-${c}.mp4`)], {stdio: ['pipe','inherit','inherit']});
      for (let f = c*CH; f < Math.min(F, (c+1)*CH); f++) { await p.evaluate(t => seek(t), f/FPS); if (!ff.stdin.write(await p.screenshot({type: 'jpeg', quality: 95}))) await once(ff.stdin, 'drain'); done++; }
      ff.stdin.end(); await once(ff, 'close'); console.log(`${done}/${F} Bilder, ${Math.round((Date.now()-start)/1000)} s`); }
    await b.close(); }));
  fs.writeFileSync(out('parts.txt'), Array.from({length: parts}, (_, i) => `file part-${i}.mp4`).join('\n'));
  execFileSync('ffmpeg', ['-v','error','-y','-f','concat','-i',out('parts.txt'),'-i',out('voice.wav'),'-c:v','copy','-af','loudnorm=I=-14:TP=-1.5:LRA=7','-ar','48000','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',out('video.mp4')], {stdio: 'inherit'});
}
srv.close();
