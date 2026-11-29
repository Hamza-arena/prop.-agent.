"""Downloadable HTML and PDF research report builder with standard limitations."""

import html
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.disclaimers import get_standard_disclaimers


def render_html_report(
    *,
    title: str,
    summary: str,
    evidence_ids: list[str],
    assumptions: list[str],
    model_versions: list[str],
    recommendations: list[dict[str, Any]] | None = None,
    trace_id: str = "",
) -> str:
    """Render a self-contained HTML research report with mandatory disclaimers."""
    generated_at = datetime.now(UTC).isoformat()
    disclaimers = get_standard_disclaimers()
    recs_html = ""
    if recommendations:
        rows = "".join(
            f"<li><strong>#{r.get('rank', '')} {html.escape(str(r.get('title', '')))}</strong> — "
            f"Asking: {html.escape(str(r.get('asking_price_formatted', '')))} "
            f"(Score: {html.escape(str(r.get('score', '')))})</li>"
            for r in recommendations
        )
        recs_html = f"<h2>Shortlist</h2><ul>{rows}</ul>"

    assumptions_html = "".join(f"<li>{html.escape(a)}</li>" for a in assumptions) or "<li>Standard defaults</li>"
    disclaimer_items = "".join(
        f"<li><strong>{html.escape(k)}:</strong> {html.escape(v)}</li>"
        for k, v in disclaimers.items()
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(title)}</title>
  <style>
    body {{ font-family: Inter, system-ui, sans-serif; color: #0f172a; max-width: 820px; margin: 2rem auto; padding: 0 1rem; }}
    h1, h2 {{ color: #0F2942; }}
    .meta {{ background: #f8fafc; border: 1px solid #cbd5e1; padding: 0.75rem 1rem; border-radius: 8px; font-size: 0.85rem; }}
    .limitations {{ background: #fffbeb; border: 1px solid #fcd34d; padding: 1rem; border-radius: 8px; margin-top: 1.5rem; font-size: 0.85rem; }}
  </style>
</head>
<body>
  <h1>{html.escape(title)}</h1>
  <div class="meta">
    <div><strong>Generated:</strong> {html.escape(generated_at)}</div>
    <div><strong>Trace ID:</strong> {html.escape(trace_id or 'n/a')}</div>
    <div><strong>Model Versions:</strong> {html.escape(', '.join(model_versions) or 'deterministic-v1')}</div>
    <div><strong>Evidence IDs:</strong> {html.escape(', '.join(evidence_ids) or 'none')}</div>
  </div>
  <h2>Executive Summary</h2>
  <p>{html.escape(summary)}</p>
  {recs_html}
  <h2>Assumptions</h2>
  <ul>{assumptions_html}</ul>
  <div class="limitations">
    <h2>Standard Limitations &amp; Legal Disclaimers</h2>
    <ul>{disclaimer_items}</ul>
  </div>
</body>
</html>
"""


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_pdf_report(
    *,
    title: str,
    summary: str,
    evidence_ids: list[str],
    assumptions: list[str],
    model_versions: list[str],
    trace_id: str = "",
) -> bytes:
    """Generate a valid single-page PDF (%PDF-1.4) with standard limitations."""
    generated_at = datetime.now(UTC).isoformat()
    disclaimers = get_standard_disclaimers()
    lines = [
        title,
        f"Generated: {generated_at} | Trace: {trace_id or 'n/a'}",
        f"Models: {', '.join(model_versions) or 'deterministic-v1'}",
        f"Evidence IDs: {', '.join(evidence_ids[:10]) or 'none'}",
        "",
        "Summary:",
        summary[:180],
        "",
        "Assumptions:",
        *[f"- {a[:100]}" for a in assumptions[:5]],
        "",
        "Standard Limitations & Legal Disclaimers:",
        f"- {disclaimers['decision_support'][:100]}",
        f"- {disclaimers['valuation'][:100]}",
        f"- {disclaimers['investment'][:100]}",
        f"- {disclaimers['ocr'][:100]}",
    ]

    text_ops = ["BT", "/F1 10 Tf", "50 760 Td", "14 TL"]
    for line in lines:
        safe = _pdf_escape(line.encode("latin-1", errors="replace").decode("latin-1"))
        text_ops.append(f"({safe}) Tj T*")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(out)


def reports_dir() -> Path:
    path = Path(__file__).resolve().parents[2] / "reports_out"
    path.mkdir(parents=True, exist_ok=True)
    return path
