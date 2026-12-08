export type Change = {
  "bp": string | null;
  "reason": string | null;
  "baseline_date": string | null;
  "current_date": string | null;
  "target_date": string | null;
  "baseline_value": string | null;
};

export type Coverage = {
  "available_series": number;
  "requested_series": number;
};

export type Event = {
  "market": string;
  "name": string;
  "status": string;
  "url": string;
  "scheduled_at": string | null;
};

export type MarketMeta = {
  "snapshot_id": string;
  "as_of": string;
  "knowledge_cutoff": string;
  "manifest_hash": string;
  "mode": string;
  "model_version": string;
  "calendar_version": string;
};

export type MarketRow = {
  "id": number;
  "series_id": string;
  "name": string;
  "market": string;
  "currency": string;
  "source_id": string;
  "quote_kind": string;
  "tenor_months": number | null;
  "frequency": string;
  "rate_pct": string | null;
  "value": string | null;
  "obs_date": string;
  "effective_date": string;
  "available_at": string;
  "ingested_at": string;
  "event_at": string | null;
  "availability_basis": string;
  "pit_eligible": boolean;
  "revision": number;
  "quality": string;
  "sha256": string;
  "request_redacted": string;
  "evidence_kind": string;
  "terms_url": string;
  "notice": string;
  "private_export": string;
  "private_view": string;
  "lag_business_days": number | null;
  "stale": boolean;
  "break_before": boolean;
  "changes": Record<string, Change>;
};

export type MissingSeries = {
  "series_id": string;
  "name": string;
  "market": string;
  "source_id": string;
  "reason": string;
};

export type Overview = {
  "observations": (MarketRow)[];
  "spreads": (Spread)[];
  "missing": (MissingSeries)[];
  "coverage": Coverage;
  "notices": (string)[];
  "history_warning": string;
};

export type Spread = {
  "series_id": string;
  "name": string;
  "market": string;
  "spread_bp": string | null;
  "obs_date": string | null;
  "reason": string;
  "changes": Record<string, Change>;
  "legs": (MarketRow)[];
};
