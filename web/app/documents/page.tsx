"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Trash2, Upload } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface ExtractedField {
  field_name: string;
  field_value: string;
  ocr_confidence: number;
}

interface DocumentReviewResult {
  document_id: number;
  filename: string;
  document_type: string;
  completeness_score: number;
  extracted_fields: ExtractedField[];
  missing_fields: string[];
  red_flags: string[];
  injection_detected: boolean;
  limitation_note: string;
}

interface DocumentSummary {
  id: number;
  filename: string;
  document_type: string;
  completeness_score: number;
  red_flags: string[];
  created_at: string;
}

export default function DocumentsPage() {
  const [consent, setConsent] = useState(false);
  const [docType, setDocType] = useState("allotment_letter");
  const [latest, setLatest] = useState<DocumentReviewResult | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const loadDocs = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/documents`);
      if (res.ok) setDocs((await res.json()) as DocumentSummary[]);
    } catch {
      // ignore initial load error if backend offline
    }
  }, []);

  useEffect(() => {
    void loadDocs();
  }, [loadDocs]);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!consent) {
      setError("You must grant explicit consent before uploading a document.");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("consent_granted", "true");
      form.append("document_type", docType);
      const res = await fetch(`${API_BASE}/documents/upload`, {
        method: "POST",
        body: form,
      });
      if (!res.ok) throw new Error("Upload failed");
      setLatest((await res.json()) as DocumentReviewResult);
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(id: number) {
    const res = await fetch(`${API_BASE}/documents/${id}`, { method: "DELETE" });
    if (res.ok) {
      setDocs((prev) => prev.filter((d) => d.id !== id));
      if (latest?.document_id === id) setLatest(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-navy">
          Document Completeness &amp; Red-Flag Extraction
        </h2>
        <p className="text-sm text-slate-600">
          Extract key fields from allotment letters, registries, and NOCs with per-field OCR confidence.
        </p>
      </div>

      <div
        role="alert"
        className="bg-amber-50 border border-amber-300 text-amber-950 px-4 py-3 rounded-lg text-xs sm:text-sm flex items-start gap-2.5"
      >
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
        <p>
          <strong>Important Legal Limitation:</strong> OCR extracts text only and{" "}
          <strong>cannot prove legal authenticity, ownership, or absence of encumbrance</strong>.
          No government or land-registry verification is performed.
        </p>
      </div>

      <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center gap-4">
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
          >
            <option value="allotment_letter">Allotment Letter</option>
            <option value="sale_deed">Sale Deed / Registry</option>
            <option value="noc">Society NOC</option>
          </select>

          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            I consent to encrypted temporary storage (90-day retention) for OCR extraction.
          </label>
        </div>

        <label className="flex flex-col items-center justify-center border-2 border-dashed border-slate-300 rounded-lg p-6 cursor-pointer hover:border-navy">
          <Upload className="h-6 w-6 text-slate-500 mb-2" />
          <span className="text-sm font-medium text-navy">
            {uploading ? "Processing OCR..." : "Upload Document (.txt, .pdf, .png, .jpg)"}
          </span>
          <input type="file" onChange={handleUpload} className="hidden" />
        </label>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-800 p-3 rounded-lg text-xs">
            {error}
          </div>
        )}
      </section>

      {latest && (
        <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-navy text-sm">
              Extraction Result: {latest.filename}
            </h3>
            <span className="text-xs font-medium px-2.5 py-1 rounded bg-slate-100 text-navy">
              Completeness: {(latest.completeness_score * 100).toFixed(0)}%
            </span>
          </div>

          {latest.red_flags.length > 0 && (
            <div className="bg-red-50 border border-red-200 text-red-900 p-3 rounded-lg text-xs space-y-1">
              <p className="font-semibold">Potential Issues — Needs Human Review:</p>
              <ul className="list-disc list-inside">
                {latest.red_flags.map((rf) => (
                  <li key={rf}>{rf}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            {latest.extracted_fields.map((f) => (
              <div key={f.field_name} className="p-3 border border-slate-200 rounded-lg">
                <div className="flex justify-between text-slate-500">
                  <span className="uppercase font-medium">{f.field_name}</span>
                  <span>OCR conf: {(f.ocr_confidence * 100).toFixed(0)}%</span>
                </div>
                <p className="text-sm font-medium text-navy mt-1">{f.field_value}</p>
              </div>
            ))}
          </div>

          {latest.missing_fields.length > 0 && (
            <p className="text-xs text-slate-600">
              Missing expected fields: {latest.missing_fields.join(", ")}
            </p>
          )}
        </section>
      )}

      {docs.length > 0 && (
        <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3">
          <h3 className="font-semibold text-navy text-sm">Uploaded Documents</h3>
          <div className="space-y-2">
            {docs.map((d) => (
              <div
                key={d.id}
                className="flex items-center justify-between border border-slate-200 rounded-lg p-3 text-xs"
              >
                <div>
                  <p className="font-medium text-navy">{d.filename}</p>
                  <p className="text-slate-500">
                    Completeness: {(d.completeness_score * 100).toFixed(0)}% • Red flags:{" "}
                    {d.red_flags.length}
                  </p>
                </div>
                <button
                  onClick={() => void handleDelete(d.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 text-red-700 bg-red-50 border border-red-200 rounded-lg"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete My Data
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
