const y = (p, t) => new Promise((o) => {
  let e = t.querySelector(p);
  e ? o(e) : new MutationObserver((s, i) => {
    Array.from(t.querySelectorAll(p)).forEach((r) => {
      o(r), i.disconnect();
    });
  }).observe(t, { childList: !0, subtree: !0 });
}), E = { trailing: !0 }, D = "/pdfjs", P = "/web/viewer.html", A = "", v = "PDF viewer window", C = "", k = "", F = "", V = "", R = "none", O = "", L = "", I = "", j = "", W = "", q = "", M = "", z = "", $ = "AUTOMATIC", x = "", H = "", N = "", b = { AUTOMATIC: 0, LIGHT: 1, DARK: 2 }, U = ["src", "viewer-path", "disable-worker", "text-layer", "disable-font-face", "disable-range", "disable-stream", "disable-auto-fetch", "verbosity", "locale", "viewer-css-theme", "viewer-extra-styles", "viewer-extra-styles-urls"];
class T extends HTMLElement {
  constructor() {
    super(), this.onIframeReady = (function(e, s = 25, i = {}) {
      if (i = { ...E, ...i }, !Number.isFinite(s)) throw new TypeError("Expected `wait` to be a finite number");
      let r, n, a, l, c = [];
      const m = (h, u) => (a = (async function(d, f, w) {
        return await d.apply(f, w);
      })(e, h, u), a.finally(() => {
        if (a = null, i.trailing && l && !n) {
          const d = m(h, l);
          return l = null, d;
        }
      }), a);
      return function(...h) {
        return a ? (i.trailing && (l = h), a) : new Promise((u) => {
          const d = !n && i.leading;
          clearTimeout(n), n = setTimeout(() => {
            n = null;
            const f = i.leading ? r : m(this, h);
            for (const w of c) w(f);
            c = [];
          }, s), d ? (r = m(this, h), u(r)) : c.push(u);
        });
      };
    })(async (e) => {
      await y("iframe", this.shadowRoot), e();
    }, 0, { leading: !0 }), this.setViewerExtraStyles = (e, s = "extra") => {
      var r, n, a, l, c;
      if (!e) return void ((n = (r = this.iframe.contentDocument) == null ? void 0 : r.head.querySelector(`style[${s}]`)) == null ? void 0 : n.remove());
      if (((l = (a = this.iframe.contentDocument) == null ? void 0 : a.head.querySelector(`style[${s}]`)) == null ? void 0 : l.innerHTML) === e) return;
      const i = document.createElement("style");
      i.innerHTML = e, i.setAttribute(s, ""), (c = this.iframe.contentDocument) == null || c.head.appendChild(i);
    }, this.injectExtraStylesLinks = (e) => {
      e && e.replace(/'|]|\[/g, "").split(",").map((s) => s.trim()).forEach((s) => {
        var n, a;
        if ((n = this.iframe.contentDocument) == null ? void 0 : n.head.querySelector(`link[href="${s}"]`)) return;
        const r = document.createElement("link");
        r.rel = "stylesheet", r.href = s, (a = this.iframe.contentDocument) == null || a.head.appendChild(r);
      });
    }, this.initialize = () => new Promise(async (e) => {
      var s;
      await y("iframe", this.shadowRoot), (s = this.iframe) == null || s.addEventListener("load", async () => {
        var i, r, n;
        await ((r = (i = this.iframe.contentWindow) == null ? void 0 : i.PDFViewerApplication) == null ? void 0 : r.initializedPromise), e((n = this.iframe.contentWindow) == null ? void 0 : n.PDFViewerApplication);
      }, { once: !0 });
    });
    const t = this.attachShadow({ mode: "open" }), o = document.createElement("template");
    o.innerHTML = `
      <style>:host{width:100%;display:block;overflow:hidden}:host iframe{height:100%}</style>
      <iframe frameborder="0" width="100%" loading="lazy" title="${this.getAttribute("iframe-title") || v}"></iframe>
    `, t.appendChild(o.content.cloneNode(!0));
  }
  static get observedAttributes() {
    return ["src", "viewer-path", "page", "search", "phrase", "zoom", "pagemode", "disable-worker", "text-layer", "disable-font-face", "disable-range", "disable-stream", "disable-auto-fetch", "verbosity", "locale", "viewer-css-theme", "viewer-extra-styles", "viewer-extra-styles-urls", "nameddest", "iframe-title"];
  }
  connectedCallback() {
    var t;
    this.iframe = (t = this.shadowRoot) == null ? void 0 : t.querySelector("iframe"), document.addEventListener("webviewerloaded", async () => {
      var o, e, s, i, r, n, a, l;
      this.setCssTheme(this.getCssThemeOption()), this.injectExtraStylesLinks(this.getAttribute("viewer-extra-styles-urls") ?? H), this.setViewerExtraStyles(this.getAttribute("viewer-extra-styles") ?? x), this.getAttribute("src") !== A && ((e = (o = this.iframe.contentWindow) == null ? void 0 : o.PDFViewerApplicationOptions) == null || e.set("defaultUrl", "")), (i = (s = this.iframe.contentWindow) == null ? void 0 : s.PDFViewerApplicationOptions) == null || i.set("disablePreferences", !0), (n = (r = this.iframe.contentWindow) == null ? void 0 : r.PDFViewerApplicationOptions) == null || n.set("pdfBugEnabled", !0), (l = (a = this.iframe.contentWindow) == null ? void 0 : a.PDFViewerApplicationOptions) == null || l.set("eventBusDispatchToDOM", !0);
    });
  }
  attributeChangedCallback(t) {
    U.includes(t) ? this.onIframeReady(() => this.mountViewer(this.getIframeSrc())) : this.onIframeReady(() => {
      this.iframe.src = this.getIframeSrc();
    });
  }
  getIframeSrc() {
    const t = this.getFullPath(this.getAttribute("src") || A), o = this.getFullPath(this.getAttribute("viewer-path") || D), e = this.getAttribute("page") || C, s = this.getAttribute("search") || k, i = this.getAttribute("phrase") || F, r = this.getAttribute("zoom") || V, n = this.getAttribute("pagemode") || R, a = this.getAttribute("disable-worker") || L, l = this.getAttribute("text-layer") || I, c = this.getAttribute("disable-font-face") || j, m = this.getAttribute("disable-range") || W, h = this.getAttribute("disable-stream") || q, u = this.getAttribute("disable-auto-fetch") || M, d = this.getAttribute("verbosity") || z, f = this.getAttribute("locale") || O, w = this.getAttribute("viewer-css-theme") || $, S = !!(this.getAttribute("viewer-extra-styles") || x), g = this.getAttribute("nameddest") || N;
    return `
${o}${P}?file=
${encodeURIComponent(t)}#page=${e}&zoom=${r}&pagemode=${n}&search=${s}&phrase=${i}&textLayer=
${l}&disableWorker=
${a}&disableFontFace=
${c}&disableRange=
${m}&disableStream=
${h}&disableAutoFetch=
${u}&verbosity=
${d}
${f ? "&locale=" + f : ""}&viewerCssTheme=
${w}&viewerExtraStyles=
${S}
${g ? "&nameddest=" + g : ""}`;
  }
  mountViewer(t) {
    var o, e;
    t && this.iframe && ((o = this.shadowRoot) == null || o.replaceChild(this.iframe.cloneNode(), this.iframe), this.iframe = (e = this.shadowRoot) == null ? void 0 : e.querySelector("iframe"), this.iframe.src = t, this.iframe.setAttribute("title", this.getAttribute("iframe-title") || v));
  }
  getFullPath(t) {
    return t.startsWith("/") ? `${window.location.origin}${t}` : t;
  }
  getCssThemeOption() {
    const t = this.getAttribute("viewer-css-theme");
    return Object.keys(b).includes(t) ? b[t] : b[$];
  }
  setCssTheme(t) {
    var o, e, s, i, r, n;
    if (t === b.DARK) {
      if (!((o = this.iframe.contentDocument) != null && o.styleSheets.length)) return;
      for (const a of Array.from(this.iframe.contentDocument.styleSheets)) if ((e = a.href) != null && e.includes("/web/viewer.css")) {
        const l = (a == null ? void 0 : a.cssRules) || [], c = Object.keys(l).filter((m) => {
          var h;
          return ((h = l[Number(m)]) == null ? void 0 : h.conditionText) === "(prefers-color-scheme: dark)";
        }).map((m) => l[Number(m)].cssText.split(`@media (prefers-color-scheme: dark) {
`)[1].split(`
}`)[0]);
        this.setViewerExtraStyles(c.join(""), "theme");
      }
    } else (i = (s = this.iframe.contentDocument) == null ? void 0 : s.head.querySelector("style[theme]")) == null || i.remove();
    (n = (r = this.iframe.contentWindow) == null ? void 0 : r.PDFViewerApplicationOptions) == null || n.set("viewerCssTheme", t);
  }
}
window.customElements.get("pdfjs-viewer-element") || (window.PdfjsViewerElement = T, window.customElements.define("pdfjs-viewer-element", T));
export {
  T as PdfjsViewerElement,
  b as ViewerCssTheme,
  T as default,
  U as hardRefreshAttributes
};
