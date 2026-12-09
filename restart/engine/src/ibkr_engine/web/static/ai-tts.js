/* 合天 AI 自然女声朗读播放器（服务端 Gemini Aoede / edge-tts 晓晓，离线或异常优雅降级浏览器中文女声）。 */
(function (root) {
  "use strict";

  var ttsSeq = 0;
  var ttsAbort = null;
  var ttsAudio = null;
  var ttsAudioUrl = "";
  var ttsActiveBtn = null;

  function extractSummary(mdText) {
    var clean = String(mdText || "")
      .replace(/```[\s\S]*?```/g, "")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/^[#>*\-\d.]+\s+/gm, "")
      .replace(/\b[0-9a-f]{6,}\.[0-9a-f]{6,}(?:\.\d+)*\b/gi, "")
      .replace(/\s+/g, " ")
      .trim();
    if (!clean) return "";
    var sentences = clean.split(/(?<=[。！？!?；;\n])/);
    var picked = sentences.slice(0, 3).join("").trim();
    return picked.length > 260 ? picked.slice(0, 260) : picked;
  }

  function resetBtn(btn) {
    if (!btn) return;
    btn.classList.remove("is-on");
    btn.textContent = "🔈 朗读摘要";
  }

  function stop() {
    ttsSeq += 1;
    if (ttsAbort) {
      try { ttsAbort.abort(); } catch (_e) {}
      ttsAbort = null;
    }
    if (ttsAudio) {
      try { ttsAudio.pause(); ttsAudio.src = ""; } catch (_e) {}
      ttsAudio = null;
    }
    if (ttsAudioUrl && root.URL && root.URL.revokeObjectURL) {
      try { root.URL.revokeObjectURL(ttsAudioUrl); } catch (_e) {}
      ttsAudioUrl = "";
    }
    if (ttsActiveBtn) {
      resetBtn(ttsActiveBtn);
      ttsActiveBtn = null;
    }
    if (root.speechSynthesis) {
      try { root.speechSynthesis.cancel(); } catch (_e) {}
    }
  }

  function pickFemaleZhVoice(voices) {
    var preferred = ["Xiaoxiao", "Xiaoyi", "Meijia", "Sinji", "Shanshan", "Lili", "Tingting"];
    var list = Array.isArray(voices) ? voices : [];
    var zhList = list.filter(function (v) { return v && v.lang && v.lang.toLowerCase().indexOf("zh") === 0; });
    if (!zhList.length) return null;
    for (var p = 0; p < preferred.length; p++) {
      var key = preferred[p].toLowerCase();
      for (var i = 0; i < zhList.length; i++) {
        var nm = String(zhList[i].name || "").toLowerCase();
        if (nm.indexOf(key) >= 0 && (nm.indexOf("natural") >= 0 || nm.indexOf("enhanced") >= 0 || nm.indexOf("premium") >= 0)) {
          return zhList[i];
        }
      }
      for (var j = 0; j < zhList.length; j++) {
        if (String(zhList[j].name || "").toLowerCase().indexOf(key) >= 0) return zhList[j];
      }
    }
    return zhList[0];
  }

  function speakBrowser(summary, mySeq, btnEl, onDone) {
    if (mySeq !== ttsSeq) return;
    if (!root.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
      if (ttsActiveBtn === btnEl) { resetBtn(btnEl); ttsActiveBtn = null; }
      if (onDone) onDone();
      return;
    }
    var utt = new SpeechSynthesisUtterance(summary);
    utt.lang = "zh-CN";
    utt.rate = 1.02;
    var voices = root.speechSynthesis.getVoices ? root.speechSynthesis.getVoices() : [];
    var chosen = pickFemaleZhVoice(voices);
    if (chosen) utt.voice = chosen;
    if (btnEl) {
      btnEl.classList.add("is-on");
      btnEl.textContent = "⏹ 停止朗读";
    }
    var finish = function () {
      if (mySeq === ttsSeq && ttsActiveBtn === btnEl) {
        resetBtn(btnEl);
        ttsActiveBtn = null;
      }
      if (onDone) onDone();
    };
    utt.onend = finish;
    utt.onerror = finish;
    root.speechSynthesis.speak(utt);
  }

  function speak(rawMd, opts) {
    var o = opts || {};
    var btnEl = o.btn || null;
    var onDone = typeof o.onDone === "function" ? o.onDone : null;
    var provider = String(o.provider || "auto");
    var headersFn = typeof o.headers === "function" ? o.headers : function () { return { "Content-Type": "application/json" }; };
    var refreshCsrf = typeof o.refreshCsrf === "function" ? o.refreshCsrf : null;

    stop();
    var summary = extractSummary(rawMd);
    if (!summary) {
      if (onDone) onDone();
      return;
    }
    var mySeq = ttsSeq;
    ttsActiveBtn = btnEl;
    if (provider === "local-fast" || !root.fetch || typeof Audio === "undefined") {
      speakBrowser(summary, mySeq, btnEl, onDone);
      return;
    }
    if (btnEl) {
      btnEl.classList.add("is-on");
      btnEl.textContent = "⏳ 合成中...";
    }
    var ctrl = root.AbortController ? new root.AbortController() : null;
    ttsAbort = ctrl;

    function fetchTts(retried) {
      return root.fetch("/api/ai/tts", {
        method: "POST",
        credentials: "same-origin",
        headers: headersFn(),
        body: JSON.stringify({ text: summary, provider: provider }),
        signal: ctrl ? ctrl.signal : undefined,
      }).then(function (r) {
        if (mySeq !== ttsSeq) return null;
        if (r && r.status === 403 && !retried && refreshCsrf) {
          return refreshCsrf().then(function (tok) {
            if (tok && mySeq === ttsSeq) return fetchTts(true);
            return null;
          });
        }
        return r;
      });
    }

    fetchTts(false)
      .then(function (resp) {
        if (!resp || mySeq !== ttsSeq) return null;
        var ct = String((resp.headers && resp.headers.get && resp.headers.get("content-type")) || "").toLowerCase();
        if (resp.ok && ct.indexOf("audio/") === 0 && typeof resp.blob === "function") {
          return resp.blob().then(function (blob) { return { kind: "audio", blob: blob }; });
        }
        return { kind: "fallback" };
      })
      .then(function (out) {
        if (!out || mySeq !== ttsSeq) return;
        ttsAbort = null;
        if (out.kind === "audio" && out.blob && out.blob.size > 0 && root.URL && root.URL.createObjectURL) {
          var url = root.URL.createObjectURL(out.blob);
          ttsAudioUrl = url;
          var audio = new Audio(url);
          ttsAudio = audio;
          if (btnEl) {
            btnEl.classList.add("is-on");
            btnEl.textContent = "⏹ 停止朗读";
          }
          var cleanup = function () {
            if (mySeq === ttsSeq) {
              if (ttsAudio === audio) ttsAudio = null;
              if (ttsAudioUrl === url) {
                try { root.URL.revokeObjectURL(url); } catch (_e) {}
                ttsAudioUrl = "";
              }
              if (ttsActiveBtn === btnEl) {
                resetBtn(btnEl);
                ttsActiveBtn = null;
              }
            }
            if (onDone) onDone();
          };
          audio.onended = cleanup;
          audio.onerror = function () {
            if (mySeq !== ttsSeq) return;
            cleanup();
            speakBrowser(summary, mySeq, btnEl, onDone);
          };
          var p = audio.play();
          if (p && typeof p.catch === "function") {
            p.catch(function () {
              if (mySeq !== ttsSeq) return;
              cleanup();
              speakBrowser(summary, mySeq, btnEl, onDone);
            });
          }
          return;
        }
        speakBrowser(summary, mySeq, btnEl, onDone);
      })
      .catch(function () {
        if (mySeq !== ttsSeq) return;
        ttsAbort = null;
        speakBrowser(summary, mySeq, btnEl, onDone);
      });
  }

  root.DeskAITts = {
    speak: speak,
    stop: stop,
    isActiveBtn: function (btn) { return !!btn && ttsActiveBtn === btn; },
    extractSummary: extractSummary,
  };
})(typeof window !== "undefined" ? window : globalThis);
