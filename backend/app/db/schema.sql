CREATE TABLE IF NOT EXISTS departments (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  contact_info TEXT,
  source_url TEXT,
  verified_on DATE
);

CREATE TABLE IF NOT EXISTS services (
  key TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  department_id INT REFERENCES departments(id),
  required_slots TEXT[] DEFAULT '{}',
  description TEXT
);

CREATE TABLE IF NOT EXISTS service_links (
  id SERIAL PRIMARY KEY,
  service_key TEXT REFERENCES services(key),
  kind TEXT CHECK (kind IN ('form', 'apply', 'info')),
  title TEXT,
  url TEXT NOT NULL,
  source_url TEXT NOT NULL,
  verified_on DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS service_fees (
  id SERIAL PRIMARY KEY,
  service_key TEXT REFERENCES services(key),
  description TEXT NOT NULL,
  amount_text TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_doc TEXT,
  page INT,
  verified_on DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS web_sources (
  id SERIAL PRIMARY KEY,
  service_key TEXT,
  url TEXT UNIQUE,
  last_fetched TIMESTAMPTZ,
  content_hash TEXT,
  stale BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  data JSONB NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS message_log (
  id BIGSERIAL PRIMARY KEY,
  session_id TEXT,
  role TEXT,
  text TEXT,
  type TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);
