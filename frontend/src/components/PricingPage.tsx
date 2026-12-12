import { type FormEvent, useCallback, useEffect, useState } from "react";
import { fetchPrices, upsertPrice } from "../api/client";
import type { PriceItem, ProviderName } from "../types/api";
import { isDemoModelName } from "./PlaygroundPage";
import { EmptyState, ErrorState, LoadingState } from "./StatusStates";

interface PricingPageProps {
  onPricingUpdated: () => void;
}

export function PricingPage({ onPricingUpdated }: PricingPageProps) {
  const [prices, setPrices] = useState<PriceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [provider, setProvider] = useState<ProviderName>("openai");
  const [model, setModel] = useState("");
  const [inputPrice, setInputPrice] = useState("");
  const [outputPrice, setOutputPrice] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const loadPrices = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchPrices();
      setPrices(rows);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load configured prices."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPrices();
  }, [loadPrices]);

  const handleEdit = (item: PriceItem) => {
    if (
      item.provider === "openai" ||
      item.provider === "anthropic" ||
      item.provider === "gemini"
    ) {
      setProvider(item.provider);
    }
    setModel(item.model);
    setInputPrice(item.input_price_per_million);
    setOutputPrice(item.output_price_per_million);
    setSaveMessage(null);
    setSaveError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving) {
      return;
    }

    const trimmedModel = model.trim();
    if (!trimmedModel) {
      setSaveError("Model identifier is required.");
      return;
    }

    setSaving(true);
    setSaveMessage(null);
    setSaveError(null);

    try {
      const saved = await upsertPrice({
        provider,
        model: trimmedModel,
        input_price_per_million: inputPrice.trim(),
        output_price_per_million: outputPrice.trim(),
      });
      setSaveMessage(
        `Saved pricing for ${saved.provider}/${saved.model} ($${saved.input_price_per_million}/1M in, $${saved.output_price_per_million}/1M out).`
      );
      await loadPrices();
      onPricingUpdated();
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : "Failed to save model pricing."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="stack-vertical">
      <section className="card">
        <div className="card-header-row">
          <div>
            <h3 className="card-title">Register or Update Model Pricing</h3>
            <p className="card-subtitle">
              Real model prices are never hardcoded. Look up standard paid-tier
              rates from the official provider pricing pages (or enter{" "}
              <code>0.00</code> to represent free-tier usage) and save them
              here in USD per 1M tokens (up to 6 decimal places).
            </p>
          </div>
          <div className="pricing-links">
            <a
              href="https://openai.com/api/pricing/"
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary link-btn"
            >
              OpenAI Pricing ↗
            </a>
            <a
              href="https://platform.claude.com/docs/en/about-claude/pricing"
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary link-btn"
            >
              Anthropic Pricing ↗
            </a>
            <a
              href="https://ai.google.dev/gemini-api/docs/pricing"
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary link-btn"
            >
              Gemini Pricing ↗
            </a>
          </div>
        </div>

        <form className="playground-form" onSubmit={handleSubmit}>
          <div className="form-grid-4">
            <label className="field">
              <span className="field-label">Provider</span>
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as ProviderName)}
                disabled={saving}
              >
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
                <option value="gemini">Google Gemini</option>
              </select>
            </label>

            <label className="field">
              <span className="field-label">Model Identifier</span>
              <input
                type="text"
                maxLength={150}
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="e.g. gemini-3.1-flash-lite, gpt-4o-mini, claude-3-5-haiku-latest"
                disabled={saving}
                required
              />
            </label>

            <label className="field">
              <span className="field-label">Input Price / 1M (USD)</span>
              <input
                type="text"
                inputMode="decimal"
                value={inputPrice}
                onChange={(e) => setInputPrice(e.target.value)}
                placeholder="e.g. 0.150000"
                disabled={saving}
                required
              />
            </label>

            <label className="field">
              <span className="field-label">Output Price / 1M (USD)</span>
              <input
                type="text"
                inputMode="decimal"
                value={outputPrice}
                onChange={(e) => setOutputPrice(e.target.value)}
                placeholder="e.g. 0.600000"
                disabled={saving}
                required
              />
            </label>
          </div>

          <div className="form-actions-row">
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : "Save Pricing"}
            </button>
            <span className="field-hint">
              Models starting with <code>demo-</code>, <code>fictional-</code>, or{" "}
              <code>mock-</code> are blocked from Live Playground calls.
            </span>
          </div>
        </form>

        {saveMessage && (
          <div className="notice-banner notice-success" role="status">
            {saveMessage}
          </div>
        )}
        {saveError && (
          <div className="notice-banner notice-danger" role="alert">
            {saveError}
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header-row">
          <div>
            <h3 className="card-title">Configured Model Pricing</h3>
            <p className="card-subtitle">
              Updating pricing applies to future requests; previously recorded
              usage costs remain unchanged.
            </p>
          </div>
        </div>

        {loading ? (
          <LoadingState label="Loading configured prices..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadPrices()} />
        ) : prices.length === 0 ? (
          <EmptyState
            title="No model prices configured"
            description="Use the form above to register pricing for a provider and model."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Provider</th>
                  <th>Model</th>
                  <th>Classification</th>
                  <th className="align-right">Input / 1M (USD)</th>
                  <th className="align-right">Output / 1M (USD)</th>
                  <th className="align-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {prices.map((item) => {
                  const demo = isDemoModelName(item.model);
                  return (
                    <tr key={item.id}>
                      <td className="font-medium">{item.provider}</td>
                      <td className="mono">{item.model}</td>
                      <td>
                        <span
                          className={`badge ${
                            demo ? "badge-warning" : "badge-success"
                          }`}
                        >
                          {demo ? "Demo / Fictional" : "Live-Eligible"}
                        </span>
                      </td>
                      <td className="align-right mono">
                        ${item.input_price_per_million}
                      </td>
                      <td className="align-right mono">
                        ${item.output_price_per_million}
                      </td>
                      <td className="align-right">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleEdit(item)}
                        >
                          Edit
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
