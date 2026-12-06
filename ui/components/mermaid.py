"""Mermaid diagrams in an iframe: dark theme, rendered once visible (safe inside tabs), optional hover tooltips."""

from __future__ import annotations

import json

import streamlit.components.v1 as components

_MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs"

_TIP_CSS = """
  body { margin: 0; background: transparent; font-family: Inter, system-ui, sans-serif; }
  .mermaid { text-align: center; }
  .mermaid svg { max-width: 100%; }
  .mermaid .node, .mermaid .node * { cursor: help; }
  .mermaid .node.hover rect, .mermaid .node.hover path, .mermaid .node.hover polygon {
    filter: drop-shadow(0 0 6px #818cf8); }
  .mermaid .cluster-label, .mermaid .cluster-label * { font-weight: 600; letter-spacing: .04em; }
  .mermaid .edgeLabel { background: #0f1117; color: #94a3b8; font-size: 11px; }
  .mermaid .node small { color: #a5b4fc; font-size: 10px; }
  #tip { position: fixed; z-index: 10; max-width: 380px; padding: 10px 12px; border-radius: 8px;
    background: #111827; color: #e2e8f0; border: 1px solid #334155; box-shadow: 0 8px 24px rgba(0,0,0,.5);
    font-size: 12px; line-height: 1.45; pointer-events: none; opacity: 0; transition: opacity .12s; }
  #tip ul { margin: 6px 0 0; padding-left: 16px; }
  #tip li + li { margin-top: 8px; }
  #tip code { color: #6ee7b7; font-size: 11px; }
  #tip .tip-title { font-weight: 600; font-size: 13px; color: #f1f5f9; }
  #tip .tip-title span { font-weight: 400; color: #94a3b8; font-size: 11px; margin-left: 6px; }
  #tip .tip-line { color: #cbd5e1; margin-top: 3px; }
  #tip .tip-why { color: #94a3b8; font-style: italic; margin-top: 3px; }
"""

_HOVER_JS = """
  const tip = document.getElementById('tip');
  const idOf = el => (el.id.match(/^flowchart-([A-Za-z0-9_]+)-\\d+$/) || [])[1];
  const place = e => {
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX + pad, y = e.clientY + pad;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - pad;
    if (y + h > window.innerHeight - 8) y = Math.max(8, window.innerHeight - h - 8);
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  };
  document.querySelectorAll('.mermaid g.node').forEach(el => {
    const html = TIPS[idOf(el)];
    if (!html) return;
    el.addEventListener('mouseenter', e => { tip.innerHTML = html; tip.style.opacity = 1; el.classList.add('hover'); place(e); });
    el.addEventListener('mousemove', place);
    el.addEventListener('mouseleave', () => { tip.style.opacity = 0; el.classList.remove('hover'); });
  });
"""


def render_mermaid(code: str, *, height: int, tips: dict[str, str] | None = None) -> None:
    """Render mermaid `code` in a scrollable iframe of `height` px; `tips` maps node ids to hover HTML."""
    tips_json = json.dumps(tips or {})
    components.html(
        f"""
        <style>{_TIP_CSS}</style>
        <div class="mermaid">{code}</div>
        <div id="tip"></div>
        <script type="module">
          import mermaid from '{_MERMAID_CDN}';
          mermaid.initialize({{ startOnLoad: false, theme: 'dark', securityLevel: 'loose',
                                flowchart: {{ curve: 'basis', nodeSpacing: 22, rankSpacing: 70, padding: 10 }},
                                themeVariables: {{ fontSize: '13px', fontFamily: 'Inter, system-ui, sans-serif',
                                                   lineColor: '#475569', edgeLabelBackground: '#0f1117' }} }});
          const visible = () => document.documentElement.clientWidth > 0 && document.documentElement.clientHeight > 0;
          while (!visible()) await new Promise(r => setTimeout(r, 250));
          await mermaid.run();
          const TIPS = {tips_json};
          {_HOVER_JS}
        </script>
        """,
        height=height,
        scrolling=True,
    )
