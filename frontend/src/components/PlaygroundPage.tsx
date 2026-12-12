import { type FormEvent, useEffect, useMemo, useState } from "react";
import {
  fetchPlaygroundStatus,
  fetchPrices,
  generatePlaygroundResponse,
} from "../api/client";
import type {
  PlaygroundGenerateResponse,
  PlaygroundStatus,
  PriceItem,
  ProviderName,
} from "../types/api";
import { formatUsd } from "../utils/currency";
import { ErrorState, LoadingState } from "./StatusStates";

interface PlaygroundPageProps {
  knownTeams: string[];
  knownProjects: string[];
  pricingVersion: number;
  onUsageRecorded: () => void;
  onNavigateToPricing: () => void;
}

const DEMO_MODEL_PREFIXES = ["demo-", "fictional-", "mock-"];

export function isDemoModelName(model: string): boolean {
  const lower = model.trim().toLowerCase();
  return DEMO_MODEL_PREFIXES.some((prefix) => lower.startsWith(prefix));
}

export function PlaygroundPage({
  knownTeams,
  knownProjects,
  pricingVersion,
  onUsageRecorded,
  onNavigateToPricing,
}: PlaygroundPageProps) {
  const [status, setStatus] = useState<PlaygroundStatus | null>(null);
  const [prices, setPrices] = useState<PriceItem[]>([]);
  const [bootLoading, setBootLoading] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);

  const [provider, setProvider] = useState<ProviderName>("openai");
  const [model, setModel] = useState("");
  const [team, setTeam] = useState("Engineering");
  const [project, setProject] = useState("PlaygroundLab");
  const [maxOutputTokens, setMaxOutputTokens] = useState(256);
  const [prompt, setPrompt] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [result, setResult] = useState<PlaygroundGenerateResponse | null>(null);

  const loadConfigAndPrices = async () => {
    setBootLoading(true);
    setBootError(null);
    try {
      const [statusRes, pricesRes] = await Promise.all([
        fetchPlaygroundStatus(),
        fetchPrices(),
      ]);
      setStatus(statusRes);
      setPrices(pricesRes);
      setMaxOutputTokens((prev) =>
        Math.min(prev, statusRes.max_output_tokens_limit || 256)
      );
    } catch (err) {
      setBootError(
        err instanceof Error
          ? err.message
          : "Failed to load playground configuration."
      );
    } finally {
      setBootLoading(false);
    }
  };

  useEffect(() => {
    void loadConfigAndPrices();
  }, [pricingVersion]);

  const liveModelsForProvider = useMemo(
    () =>
      prices.filter(
        (item) => item.provider === provider && !isDemoModelName(item.model)
      ),
    [prices, provider]
  );

  const demoModelsForProvider = useMemo(
    () =>
      prices.filter(
        (item) => item.provider === provider && isDemoModelName(item.model)
      ),
    [prices, provider]
  );

  useEffect(() => {
    if (liveModelsForProvider.length === 0) {
      setModel("");
      return;
    }
    if (!liveModelsForProvider.some((item) => item.model === model)) {
      setModel(liveModelsForProvider[0].model);
    }
  }, [liveModelsForProvider, model]);

  const selectedProviderConfigured =
    provider === "openai"
      ? status?.openai_configured ?? false
      : provider === "anthropic"
      ? status?.anthropic_configured ?? false
      : status?.gemini_configured ?? false;

  const missingKeyEnvName =
    provider === "openai"
      ? "OPENAI_API_KEY"
      : provider === "anthropic"
      ? "ANTHROPIC_API_KEY"
      : "GEMINI_API_KEY";

  const providerLabel =
    provider === "openai"
      ? "OpenAI"
      : provider === "anthropic"
      ? "Anthropic"
      : "Google Gemini";

  const maxTokenCap = status?.max_output_tokens_limit ?? 512;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) {
      return;
    }

    const trimmedTeam = team.trim();
    const trimmedProject = project.trim();
    const trimmedPrompt = prompt.trim();

    if (!model) {
      setSubmitError(
        "Select a configured non-demo model first. Add real model pricing on the Model Pricing page."
      );
      return;
    }
    if (!trimmedTeam || !trimmedProject || !trimmedPrompt) {
      setSubmitError("Team, project, and prompt are all required.");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      const response = await generatePlaygroundResponse({
        provider,
        model,
        team: trimmedTeam,
        project: trimmedProject,
        prompt: trimmedPrompt,
        max_output_tokens: maxOutputTokens,
      });
      setResult(response);
      onUsageRecorded();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : "Live LLM generation failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (bootLoading) {
    return (
      <section className="card">
        <LoadingState label="Loading Live LLM Playground..." />
      </section>
    );
  }

  if (bootError) {
    return (
      <section className="card">
        <ErrorState message={bootError} onRetry={() => void loadConfigAndPrices()} />
      </section>
    );
  }

  return (
    <div className="stack-vertical">
      <section className="card">
        <div className="card-header-row">
          <div>
            <div className="title-with-badge">
              <h3 className="card-title">Live LLM Playground</h3>
              <span className="scope-pill">
                Real SDK Request · Output capped at {maxTokenCap} tokens
              </span>
            </div>
            <p className="card-subtitle">
              Sends one request to the selected provider via the backend SDK,
              extracts actual token usage, calculates estimated USD cost from
              your configured rates (or $0.00 for free-tier entries), and records
              it with <code>source = playground</code>. Prompts and responses are
              not stored in PostgreSQL.
            </p>
          </div>
        </div>

        {!selectedProviderConfigured && (
          <div className="notice-banner notice-warning" role="status">
            <div>
              <strong>
                {missingKeyEnvName} is not configured on the backend.
              </strong>{" "}
              Add the key to your backend <code>.env</code> file and restart the
              backend container to run live {providerLabel} requests. All
              analytics and demo tools continue working without API keys.
            </div>
          </div>
        )}

        {liveModelsForProvider.length === 0 && (
          <div className="notice-banner notice-info" role="status">
            <div>
              <strong>No live-eligible {providerLabel} models configured.</strong>{" "}
              {demoModelsForProvider.length > 0
                ? `Found ${demoModelsForProvider.length} fictional demo model(s), which cannot be sent to real providers.`
                : "Register a real model and its per-million pricing first (use $0.00 for free-tier tracking)."}
            </div>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onNavigateToPricing}
            >
              Configure Model Pricing
            </button>
          </div>
        )}

        <form className="playground-form" onSubmit={handleSubmit}>
          <div className="form-grid-3">
            <label className="field">
              <span className="field-label">Provider</span>
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as ProviderName)}
                disabled={submitting}
              >
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
                <option value="gemini">Google Gemini</option>
              </select>
            </label>

            <label className="field">
              <span className="field-label">Model (Configured Non-Demo)</span>
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                disabled={submitting || liveModelsForProvider.length === 0}
              >
                {liveModelsForProvider.length === 0 ? (
                  <option value="">No live models configured</option>
                ) : (
                  liveModelsForProvider.map((item) => (
                    <option key={`${item.provider}-${item.model}`} value={item.model}>
                      {item.model} (${item.input_price_per_million}/1M in · $
                      {item.output_price_per_million}/1M out)
                    </option>
                  ))
                )}
              </select>
            </label>

            <label className="field">
              <span className="field-label">
                Max Output Tokens (1–{maxTokenCap})
              </span>
              <input
                type="number"
                min={1}
                max={maxTokenCap}
                value={maxOutputTokens}
                onChange={(e) =>
                  setMaxOutputTokens(
                    Math.max(1, Math.min(maxTokenCap, Number(e.target.value) || 1))
                  )
                }
                disabled={submitting}
              />
            </label>
          </div>

          <div className="form-grid-2">
            <label className="field">
              <span className="field-label">Team Name</span>
              <input
                type="text"
                list="playground-team-options"
                maxLength={100}
                value={team}
                onChange={(e) => setTeam(e.target.value)}
                placeholder="e.g. Engineering"
                disabled={submitting}
                required
              />
              <datalist id="playground-team-options">
                {knownTeams.map((t) => (
                  <option key={t} value={t} />
                ))}
              </datalist>
            </label>

            <label className="field">
              <span className="field-label">Project Name</span>
              <input
                type="text"
                list="playground-project-options"
                maxLength={150}
                value={project}
                onChange={(e) => setProject(e.target.value)}
                placeholder="e.g. CodeAssistant"
                disabled={submitting}
                required
              />
              <datalist id="playground-project-options">
                {knownProjects.map((p) => (
                  <option key={p} value={p} />
                ))}
              </datalist>
            </label>
          </div>

          <label className="field">
            <span className="field-label">Prompt</span>
            <textarea
              rows={4}
              maxLength={4000}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Enter a short prompt to test live token tracking..."
              disabled={submitting}
              required
            />
          </label>

          <div className="form-actions-row">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={
                submitting ||
                !selectedProviderConfigured ||
                liveModelsForProvider.length === 0
              }
            >
              {submitting ? "Generating & Recording..." : "Send Prompt"}
            </button>
            <span className="field-hint">
              Never auto-retried on failure to avoid duplicate provider billing.
            </span>
          </div>
        </form>

        {submitError && (
          <div className="notice-banner notice-danger" role="alert">
            {submitError}
          </div>
        )}
      </section>

      {result && (
        <section className="card" aria-label="Latest playground response">
          <div className="card-header-row">
            <div>
              <div className="title-with-badge">
                <h3 className="card-title">Response & Verified Accounting</h3>
                <span className="badge badge-playground">
                  Recorded · Usage #{result.usage_id}
                </span>
              </div>
              <p className="card-subtitle">
                {result.provider}/{result.model} · Team: {result.team} · Project:{" "}
                {result.project} · Timestamp:{" "}
                <span className="mono">{result.timestamp}</span>
              </p>
            </div>
          </div>

          <div className="playground-metrics-grid">
            <div className="forecast-stat">
              <span className="metric-label">Input Tokens</span>
              <strong className="forecast-value mono">
                {result.input_tokens.toLocaleString("en-US")}
              </strong>
            </div>
            <div className="forecast-stat">
              <span className="metric-label">Output Tokens</span>
              <strong className="forecast-value mono">
                {result.output_tokens.toLocaleString("en-US")}
              </strong>
              {typeof result.thinking_tokens === "number" &&
                result.thinking_tokens > 0 && (
                  <span className="field-hint">
                    Includes {result.thinking_tokens.toLocaleString("en-US")}{" "}
                    thinking tokens
                  </span>
                )}
            </div>
            <div className="forecast-stat">
              <span className="metric-label">Total Tokens</span>
              <strong className="forecast-value mono">
                {result.total_tokens.toLocaleString("en-US")}
              </strong>
            </div>
            <div className="forecast-stat">
              <span className="metric-label">Estimated Cost (USD)</span>
              <strong className="forecast-value mono text-primary">
                {formatUsd(result.cost)}
              </strong>
              <span className="field-hint">
                Based on configured rates (not a provider invoice)
              </span>
            </div>
          </div>

          <div className="response-box">
            <div className="field-label">Generated AI Response</div>
            <pre className="response-pre">{result.response_text}</pre>
          </div>
        </section>
      )}
    </div>
  );
}
