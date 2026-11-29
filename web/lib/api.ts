export interface HealthResponse {
  status: "ok";
  app_name: string;
  environment: string;
  llm_provider: string;
  llm_fallback_mode: boolean;
  disclaimers: Record<string, string>;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Health check failed with status ${res.status}`);
  }
  return (await res.json()) as HealthResponse;
}
