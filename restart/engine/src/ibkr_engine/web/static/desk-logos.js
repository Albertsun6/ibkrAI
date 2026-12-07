/* 公司徽标与官网图标解析（window.DeskLogos）。
   官网图标叠在字母圆上，加载失败或自然宽度小于 32px 时退回字母圆；IBM 使用内联蓝色条纹字标。 */
(function () {
  "use strict";

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  var LOGO_MIN = 32;
  var logoOK = {};
  var LOGO_SRC = {
    IBM: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='256' height='256' viewBox='-3.156 -2.360 28.694 28.694'%3E%3Cpath fill='%230F62FE' d='M16.21 8.13l-.216-.624h-3.56v.624zm.413 1.19l-.216-.623h-3.973v.624zm2.65 7.147h3.107v-.624h-3.108zm0-1.192h3.107v-.623h-3.108zm0-1.19h1.864v-.624h-1.865zm0-1.191h1.864v-.624h-1.865zm0-1.191h1.864v-.624h-3.555l-.175.504-.175-.504h-3.555v.624h1.865v-.574l.2.574h3.33l.2-.574zm1.864-1.815h-3.142l-.217.624h3.359zm-7.46 3.006h1.865v-.624h-1.865zm0 1.19h1.865v-.623h-1.865zm-1.243 1.191h3.108v-.623h-3.108zm0 1.192h3.108v-.624h-3.108zm6.386-8.961l-.216.624h3.776v-.624zm-.629 1.815h4.19v-.624h-3.974zm-4.514 1.19h3.359l-.216-.623h-3.143zm2.482 2.383h2.496l.218-.624h-2.932zm.417 1.19h1.662l.218-.623h-2.098zm.416 1.191h.83l.218-.623h-1.266zm.414 1.192l.217-.624h-.432zm-12.433-.006l4.578.006c.622 0 1.18-.237 1.602-.624h-6.18zm4.86-3v.624h2.092c0-.216-.03-.425-.083-.624zm-3.616.624h1.865v-.624H6.217zm3.617-3.573h2.008c.053-.199.083-.408.083-.624H9.834zm-3.617 0h1.865v-.624H6.217zM9.55 7.507H4.973v.624h6.18a2.36 2.36 0 00-1.602-.624zm2.056 1.191H4.973v.624h6.884a2.382 2.382 0 00-.25-.624zm-5.39 2.382v.624h4.87c.207-.176.382-.387.519-.624zm4.87 1.191h-4.87v.624h5.389a2.39 2.39 0 00-.519-.624zm-6.114 3.006h6.634c.11-.193.196-.402.25-.624H4.973zM0 8.13h4.352v-.624H0zm0 1.191h4.352v-.624H0zm1.243 1.191h1.865v-.624H1.243zm0 1.191h1.865v-.624H1.243zm0 1.19h1.865v-.623H1.243zm0 1.192h1.865v-.624H1.243zM0 15.276h4.352v-.623H0zm0 1.192h4.352v-.624H0Z'/%3E%3C/svg%3E"
  };
  var LOGO_PALETTE = [
    "#2563EB", "#0EA5E9", "#0D9488", "#16A34A", "#D97706",
    "#EA580C", "#DC2626", "#9333EA", "#4F46E5", "#DB2777"
  ];
  var LOGO_DOMAINS = {
    NVDA: "nvidia.com", AMD: "amd.com", TSM: "tsmc.com", AMAT: "appliedmaterials.com", MU: "micron.com", SNDK: "sandisk.com",
    LITE: "lumentum.com", DELL: "dell.com", BE: "bloomenergy.com", NBIS: "nebius.com", CRWV: "coreweave.com", MSFT: "microsoft.com",
    META: "meta.com", TSLA: "tesla.com", SPCX: "spacex.com", AAPL: "apple.com", GOOGL: "google.com", GOOG: "google.com",
    JPM: "jpmorganchase.com", V: "visa.com", "BRK.B": "berkshirehathaway.com", "BRK.A": "berkshirehathaway.com",
    JNJ: "jnj.com", UNH: "uhc.com", MRK: "merck.com", AMZN: "amazon.com", WMT: "corporate.walmart.com",
    XOM: "exxon.com", CVX: "chevron.com", CAT: "caterpillar.com", NFLX: "netflix.com", COST: "costco.com",
    COP: "conocophillips.com", MPC: "marathonpetroleum.com", ZION: "zionsbancorporation.com", WAL: "westernalliancebancorp.com", LLY: "lilly.com",
    NEM: "newmont.com", AEM: "agnicoeagle.com", B: "barrick.com", AU: "anglogoldashanti.com", GFI: "goldfields.com",
    KGC: "kinross.com", WPM: "wheatonpm.com", FNV: "franco-nevada.com", RGLD: "royalgold.com", SIG: "signetjewelers.com",
    SII: "sprott.com", CEG: "constellationenergy.com", VST: "vistracorp.com", TLN: "talenenergy.com", NRG: "nrg.com",
    NEE: "nexteraenergy.com", ETR: "entergy.com", BEP: "brookfieldrenewable.com", D: "dominionenergy.com", AEP: "aep.com",
    SO: "southerncompany.com", DUK: "duke-energy.com", XEL: "xcelenergy.com", PCG: "pge.com", AES: "aes.com",
    OKLO: "oklo.com", SMR: "nuscalepower.com", CCJ: "cameco.com", GEV: "gevernova.com",
    NOK: "nokia.com", ANT: "anthropic.com", IBKR: "interactivebrokers.com", AVGO: "broadcom.com",
    ORCL: "oracle.com", CRM: "salesforce.com", ADBE: "adobe.com", QCOM: "qualcomm.com", TXN: "ti.com",
    INTC: "intel.com", LRCX: "lamresearch.com", KLAC: "kla.com", ASML: "asml.com", ARM: "arm.com",
    MRVL: "marvell.com", SMCI: "supermicro.com", ANET: "arista.com", VRT: "vertiv.com", PLTR: "palantir.com",
    COIN: "coinbase.com", HOOD: "robinhood.com", SOFI: "sofi.com", MSTR: "strategy.com", CRWD: "crowdstrike.com",
    PANW: "paloaltonetworks.com", SNOW: "snowflake.com", NET: "cloudflare.com", DDOG: "datadoghq.com", NOW: "servicenow.com",
    SHOP: "shopify.com", UBER: "uber.com", ABNB: "airbnb.com", SPOT: "spotify.com", RDDT: "redditinc.com",
    BABA: "alibabagroup.com", PDD: "pddholdings.com", JD: "jd.com", BIDU: "baidu.com", NIO: "nio.com",
    LI: "lixiang.com", XPEV: "xiaopeng.com", FUTU: "futunn.com",
    COHR: "coherent.com", CBRS: "cerebras.ai", ASTS: "ast-science.com", ALAB: "asteralabs.com",
    MRNA: "modernatx.com", IONQ: "ionq.com", CRDO: "credosemi.com", RKLB: "rocketlabusa.com",
    SKHY: "skhynix.com", STX: "seagate.com", OKTA: "okta.com", P: "everpuredata.com",
    ACN: "accenture.com", CIEN: "ciena.com", TER: "teradyne.com", GLW: "corning.com"
  };

  function logoColor(key) {
    var h = 0;
    for (var i = 0; i < key.length; i += 1) h = ((h * 31) + key.charCodeAt(i)) >>> 0;
    return LOGO_PALETTE[h % LOGO_PALETTE.length];
  }

  function logoURL(domain) {
    return "https://t1.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://" + domain + "&size=256";
  }

  function logoHtml(row) {
    var sym = String((row && row.symbol) || "");
    var key = sym.toUpperCase();
    var src = LOGO_SRC[key] || "";
    var domain = src ? "" : (LOGO_DOMAINS[key] || "");
    var img = "";
    if ((src || domain) && logoOK[key] !== false) {
      img = '<img class="lgi' + (src ? " wm" : "") + (logoOK[key] ? " ok" : "") + '" data-lg="' + esc(key) +
        '" src="' + (src || logoURL(domain)) + '" loading="lazy" decoding="async" alt="" referrerpolicy="no-referrer">';
    }
    return '<span class="lg" style="--lg-bg:' + logoColor(key || "A") + '">' + esc(sym ? sym.slice(0, 1) : "?") + img + "</span>";
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("load", function (event) {
      var im = event.target;
      if (!im || !im.getAttribute || !im.getAttribute("data-lg")) return;
      var key = im.getAttribute("data-lg");
      if (im.naturalWidth >= LOGO_MIN) { logoOK[key] = true; im.classList.add("ok"); }
      else { logoOK[key] = false; im.remove(); }
    }, true);
    document.addEventListener("error", function (event) {
      var im = event.target;
      if (!im || !im.getAttribute || !im.getAttribute("data-lg")) return;
      logoOK[im.getAttribute("data-lg")] = false;
      im.remove();
    }, true);
  }

  window.DeskLogos = {
    logoURL: logoURL,
    logoHtml: logoHtml,
    LOGO_DOMAINS: LOGO_DOMAINS,
    LOGO_SRC: LOGO_SRC
  };
})();
