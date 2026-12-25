// Writes ../demo.gif, ../demo.mp4. Needs playwright-core, Google Chrome and ffmpeg.
// Usage: NODE_PATH=<folder with playwright-core> node demo/render.cjs
const { chromium } = require('playwright-core');
const { execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');
const FPS = 10, out = path.dirname(__dirname);
(async () => {
  const frames = fs.mkdtempSync(path.join(os.tmpdir(), 'faq-demo-'));
  const browser = await chromium.launch({ channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 960, height: 540 }, deviceScaleFactor: 1.5 });
  await page.goto('file://' + path.join(__dirname, 'demo.html'));
  await page.evaluate(async () => { render(3); await document.fonts.ready; });
  const total = FPS * await page.evaluate('DURATION');
  let last, shot;
  for (let i = 0; i < total; i++) {
    const now = await page.evaluate((t) => { render(t); return document.body.innerHTML; }, i / FPS);
    if (now !== last) shot = await page.screenshot(); // most frames repeat the one before
    last = now;
    fs.writeFileSync(path.join(frames, String(i).padStart(4, '0') + '.png'), shot);
  }
  await browser.close();
  const ffmpeg = (...args) => execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', path.join(frames, '%04d.png'), ...args]);
  ffmpeg('-vf', 'split[a][b];[a]palettegen=max_colors=48[p];[b][p]paletteuse=dither=none:diff_mode=rectangle', path.join(out, 'demo.gif'));
  ffmpeg('-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-r', '30', '-movflags', '+faststart', path.join(out, 'demo.mp4'));
  fs.rmSync(frames, { recursive: true });
})();
