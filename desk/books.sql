CREATE TABLE portfolio (
    id uuid PRIMARY KEY, owner_name text NOT NULL DEFAULT 'local',
    name text NOT NULL, base_ccy text NOT NULL CHECK(base_ccy IN ('KRW','USD')),
    namespace text NOT NULL CHECK(namespace IN ('actual','synthetic')),
    version integer NOT NULL DEFAULT 0, created_at timestamptz NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE portfolio_event (
    portfolio_id uuid NOT NULL REFERENCES portfolio(id), seq integer NOT NULL,
    event_key text NOT NULL, kind text NOT NULL, day date NOT NULL,
    term_version bigint REFERENCES bond_terms(version_id), body jsonb NOT NULL,
    reversal_of integer, created_at timestamptz NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(portfolio_id,seq), UNIQUE(portfolio_id,event_key), UNIQUE(portfolio_id,reversal_of),
    FOREIGN KEY(portfolio_id,reversal_of) REFERENCES portfolio_event(portfolio_id,seq)
);
CREATE TABLE portfolio_posting (
    portfolio_id uuid NOT NULL, revision integer NOT NULL, line integer NOT NULL,
    effective_day date NOT NULL, event_ref text NOT NULL, currency text NOT NULL,
    account text NOT NULL, delta numeric NOT NULL,
    PRIMARY KEY(portfolio_id,revision,line),
    FOREIGN KEY(portfolio_id,revision) REFERENCES portfolio_event(portfolio_id,seq)
);
CREATE TABLE portfolio_close (
    id text PRIMARY KEY, portfolio_id uuid NOT NULL REFERENCES portfolio(id),
    day date NOT NULL, revision integer NOT NULL, previous_id text REFERENCES portfolio_close(id),
    inputs jsonb NOT NULL, facts jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX portfolio_close_history ON portfolio_close(portfolio_id,day DESC,created_at DESC);
