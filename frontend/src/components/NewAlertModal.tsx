import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Bot,
  ChevronDown,
  Crosshair,
  Loader2,
  MapPin,
  Radio,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  UserRound,
} from "lucide-react";
import { api, ApiError } from "../api";
import type { IngestResponse, Severity, SourceKey } from "../types";
import { SOURCE_OPTIONS, SOURCE_SHORT } from "../utils";
import { Dialog } from "./Dialog";

interface NewAlertModalProps {
  operator: string;
  onClose: () => void;
  onCreated: (result: IngestResponse) => void;
}

const FALLBACK_SAMPLES = [
  {
    id: "operator-collision",
    label: "Operator · collision",
    source: "operator" as SourceKey,
    text: "Two-car collision on GE Road near Raipur Junction. One driver is trapped and bleeding. Eastbound lane is blocked.",
    location_text: "GE Road near Raipur Junction",
  },
  {
    id: "cctv-smoke",
    label: "CCTV · smoke",
    source: "cctv" as SourceKey,
    text: "Camera 7 reports thick smoke from a ventilation shaft at Raipur Junction. Staff are moving passengers toward Ghadi Chowk. No injuries reported.",
    location_text: "Raipur Junction",
  },
  {
    id: "sensor-flood",
    label: "Sensor · flooding",
    source: "sensor" as SourceKey,
    text: "Water sensor reports 20 cm of standing water at the Katora Talab underpass. Pedestrian route impassable, water still rising.",
    location_text: "Katora Talab",
  },
  {
    id: "crowd-cyclist",
    label: "Crowd · cyclist injury",
    source: "crowd" as SourceKey,
    text: "A cyclist was knocked down by a delivery van at Ghadi Chowk. The cyclist is conscious but bleeding from the arm. Road is partially blocked.",
    location_text: "Ghadi Chowk",
  },
  {
    id: "operator-scooter",
    label: "Operator · scooter collision",
    source: "operator" as SourceKey,
    text: "A scooter and a pedestrian collided near the ticket counter at Gole Bazaar. One person fell and has a leg injury; part of the footpath is blocked.",
    location_text: "Gole Bazaar",
  },
];

const sourceIcons: Record<SourceKey, typeof UserRound> = {
  operator: UserRound,
  cctv: Radio,
  sensor: Radio,
  anpr: Crosshair,
  crowd: ScanSearch,
};

export function NewAlertModal({ operator, onClose, onCreated }: NewAlertModalProps) {
  const [text, setText] = useState("");
  const [source, setSource] = useState<SourceKey>("operator");
  const [reporter, setReporter] = useState("");
  const [locationText, setLocationText] = useState("");
  const [peopleHint, setPeopleHint] = useState("");
  const [severityHint, setSeverityHint] = useState<"" | Severity>("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [advanced, setAdvanced] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [samples, setSamples] = useState(FALLBACK_SAMPLES);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    let active = true;
    api
      .getSamples()
      .then((response) => {
        if (!active || !response.items.length) return;
        const merged = [...response.items, ...FALLBACK_SAMPLES.filter((sample) => !response.items.some((item) => item.id === sample.id))];
        setSamples(merged);
      })
      .catch(() => {
        // Offline samples are still usable; ingestion will report API errors.
      });
    return () => {
      active = false;
    };
  }, []);

  const sourceMeta = useMemo(
    () => SOURCE_OPTIONS.find((option) => option.value === source) ?? SOURCE_OPTIONS[0],
    [source],
  );

  const textLength = text.trim().length;
  const validCoordinates =
    (lat.trim() === "" && lon.trim() === "") || (lat.trim() !== "" && lon.trim() !== "");
  const canSubmit = textLength >= 8 && textLength <= 2000 && validCoordinates && !submitting;

  function applySample(sample: (typeof FALLBACK_SAMPLES)[number]) {
    setText(sample.text);
    setSource(sample.source);
    setLocationText(sample.location_text);
    setReporter(sample.source === "operator" ? "A. Tanaka" : "");
    setError(null);
    textareaRef.current?.focus();
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await api.createAlert(
        {
          text: text.trim(),
          source,
          reporter: reporter.trim() || null,
          location_text: locationText.trim() || null,
          lat: lat.trim() ? Number(lat) : null,
          lon: lon.trim() ? Number(lon) : null,
          people_hint: peopleHint.trim() === "" ? null : Number(peopleHint),
          severity_hint: severityHint || null,
        },
        operator,
      );
      onCreated(result);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The alert could not be ingested.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title="Ingest an alert"
      eyebrow="New report · human-in-the-loop triage"
      subtitle="Short natural-language text is converted into a validated record. The LLM extracts facts only; priority is computed locally."
      icon={<Sparkles size={20} />}
      size="lg"
      className="intake-dialog"
      footer={
        <>
          <span className="footer-shortcut">
            <kbd>⌘</kbd>/<kbd>Ctrl</kbd> + <kbd>Enter</kbd> to run triage
          </span>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={submitting}>
            Cancel
          </button>
          <button type="submit" form="new-alert-form" className="btn btn-primary" disabled={!canSubmit}>
            {submitting ? <Loader2 size={16} className="spin" aria-hidden="true" /> : <Sparkles size={16} aria-hidden="true" />}
            {submitting ? "Triaging…" : "Run triage"}
          </button>
        </>
      }
    >
      <div className="ingest-layout">
        <form id="new-alert-form" className="ingest-form" onSubmit={submit}>
          <div className="sample-strip">
            <span className="field-label">Load a sample</span>
            <div className="sample-chips">
              {samples.map((sample) => (
                <button
                  type="button"
                  key={sample.id}
                  className="sample-chip"
                  onClick={() => applySample(sample)}
                >
                  <span className={`sample-source source-${sample.source}`}>{SOURCE_SHORT[sample.source]}</span>
                  {sample.label.split("·").slice(1).join("·").trim()}
                </button>
              ))}
            </div>
          </div>

          <div className="field">
            <span className="field-label">Source channel</span>
            <div className="source-choice-grid">
              {SOURCE_OPTIONS.map((option) => {
                const Icon = sourceIcons[option.value];
                return (
                  <button
                    type="button"
                    key={option.value}
                    className={`source-choice ${source === option.value ? "is-selected" : ""}`}
                    onClick={() => setSource(option.value)}
                    title={option.hint}
                  >
                    <Icon size={15} aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
            <span className="field-hint">
              {source === "operator"
                ? "Human operator report."
                : `${sourceMeta.hint}. The channel is treated as a simulated IoT feed.`}
            </span>
          </div>

          <label className="field">
            <span className="field-label">
              Alert report <em>required</em>
              <span className={`char-count ${textLength > 2000 ? "is-over" : ""}`}>{textLength}/2000</span>
            </span>
            <textarea
              ref={textareaRef}
              className="input textarea report-textarea"
              rows={7}
              maxLength={2000}
              placeholder="e.g. Two-car collision on GE Road near Raipur Junction. One driver is trapped and bleeding. Eastbound lane is blocked."
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setError(null);
              }}
              onKeyDown={(event) => {
                if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                  event.preventDefault();
                  void submit();
                }
              }}
              autoFocus
            />
            <span className="field-hint">
              Only what the report states is used. Unknown values remain explicitly uncertain.
            </span>
          </label>

          <div className="form-grid two">
            <label className="field">
              <span className="field-label">Reporter <span className="optional">optional</span></span>
              <input
                className="input"
                maxLength={80}
                placeholder="Name, callsign or sensor ID"
                value={reporter}
                onChange={(event) => setReporter(event.target.value)}
              />
            </label>
            <label className="field">
              <span className="field-label">Location text <span className="optional">optional</span></span>
              <input
                className="input"
                maxLength={200}
                placeholder="Landmark or street phrase"
                value={locationText}
                onChange={(event) => setLocationText(event.target.value)}
              />
            </label>
          </div>

          <button
            type="button"
            className={`advanced-toggle ${advanced ? "is-open" : ""}`}
            onClick={() => setAdvanced((current) => !current)}
            aria-expanded={advanced}
          >
            <ChevronDown size={15} aria-hidden="true" />
            Operator hints & coordinates
            <span>{advanced ? "Hide" : "Show"}</span>
          </button>

          {advanced ? (
            <div className="advanced-panel">
              <div className="form-grid three">
                <label className="field">
                  <span className="field-label">People affected</span>
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={10000}
                    placeholder="Unknown"
                    value={peopleHint}
                    onChange={(event) => setPeopleHint(event.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Severity hint</span>
                  <select
                    className="input select"
                    value={severityHint}
                    onChange={(event) => setSeverityHint(event.target.value as "" | Severity)}
                  >
                    <option value="">Derive from signals</option>
                    <option value="S1">S1 · Critical</option>
                    <option value="S2">S2 · High</option>
                    <option value="S3">S3 · Moderate</option>
                    <option value="S4">S4 · Low</option>
                  </select>
                </label>
                <div className="field">
                  <span className="field-label">
                    Coordinates
                    <span className={`coord-status ${validCoordinates ? "" : "is-invalid"}`}>
                      {validCoordinates ? "both or none" : "both required"}
                    </span>
                  </span>
                  <div className="coord-row">
                    <input
                      className="input"
                      inputMode="decimal"
                      placeholder="Lat"
                      value={lat}
                      onChange={(event) => setLat(event.target.value)}
                    />
                    <input
                      className="input"
                      inputMode="decimal"
                      placeholder="Lon"
                      value={lon}
                      onChange={(event) => setLon(event.target.value)}
                    />
                  </div>
                </div>
              </div>
              <p className="advanced-note">
                <MapPin size={13} aria-hidden="true" />
                Without coordinates, the offline gazetteer resolves the location text to a landmark or labels
                the district centroid as approximate.
              </p>
            </div>
          ) : null}

          {error ? (
            <div className="form-error" role="alert">
              <ShieldCheck size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}
        </form>

        <aside className="ingest-aside">
          <div className="pipeline-card">
            <span className="eyebrow">Deterministic pipeline</span>
            <h3>What happens on submit</h3>
            <ol className="pipeline-steps">
              <li>
                <span className="step-number">01</span>
                <div>
                  <strong>Extract facts</strong>
                  <p>Rules always run. A configured LLM may add validated facts.</p>
                </div>
              </li>
              <li>
                <span className="step-number">02</span>
                <div>
                  <strong>Validate & geocode</strong>
                  <p>Controlled vocabulary, explicit uncertainty, offline landmark lookup.</p>
                </div>
              </li>
              <li>
                <span className="step-number">03</span>
                <div>
                  <strong>Score & compare</strong>
                  <p>Transparent weights produce a band; related alerts become review suggestions.</p>
                </div>
              </li>
              <li>
                <span className="step-number">04</span>
                <div>
                  <strong>Human review</strong>
                  <p>Nothing dispatches, resolves, merges, or overrides priority automatically.</p>
                </div>
              </li>
            </ol>
          </div>

          <div className="ai-scope-card">
            <div className="ai-scope-heading">
              <Bot size={16} aria-hidden="true" />
              <strong>AI scope</strong>
            </div>
            <ul>
              <li>May extract facts and draft summaries.</li>
              <li>May suggest checklist steps.</li>
              <li>Cannot set priority, dispatch, or change status.</li>
            </ul>
          </div>
        </aside>
      </div>
    </Dialog>
  );
}
