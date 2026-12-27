// 中文配音：把 edge-tts 接进 argo。
import { defineConfig } from '@argo-video/cli';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const VOICE = 'zh-CN-XiaoxiaoNeural';
const engine = {
  describe: () => ({ engine: 'edge-tts', model: VOICE }),
  async generate(text, o = {}) {
    const d = mkdtempSync(join(tmpdir(), 'ht-tts-'));
    try {
      execFileSync(process.env.HT_TTS, ['--voice', o.voice || VOICE, '--rate=+6%', '--text', text, '--write-media', join(d, 'a.mp3')], { stdio: 'pipe' });
      execFileSync('ffmpeg', ['-y', '-v', 'error', '-i', join(d, 'a.mp3'), '-ac', '1', '-c:a', 'pcm_f32le', join(d, 'a.wav')]);
      return readFileSync(join(d, 'a.wav'));
    } finally { rmSync(d, { recursive: true, force: true }); }
  },
};
export default defineConfig({
  baseURL: process.env.HT_PANEL,
  video: { width: 1440, height: 810, fps: 30, browser: 'chromium', deviceScaleFactor: 1, browserChannel: 'chrome' },
  tts: { engine, defaultVoice: VOICE },
});
