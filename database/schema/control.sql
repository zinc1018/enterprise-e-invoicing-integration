PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS receipt(
  ref TEXT PRIMARY KEY, digest TEXT NOT NULL, country TEXT NOT NULL,
  profile TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artifact(
  ref TEXT REFERENCES receipt, seq INTEGER, sha TEXT, original BLOB, PRIMARY KEY(ref,seq));
CREATE TABLE IF NOT EXISTS canonical(
  ref TEXT PRIMARY KEY REFERENCES receipt, business_key TEXT, document TEXT, checks TEXT,
  vendor TEXT, matching TEXT);
CREATE INDEX IF NOT EXISTS business_lookup ON canonical(business_key);
CREATE TABLE IF NOT EXISTS order_evidence(
  ref TEXT PRIMARY KEY REFERENCES receipt, quantities TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(
  ref TEXT PRIMARY KEY REFERENCES receipt, business_key TEXT UNIQUE, po TEXT UNIQUE, message TEXT);
CREATE TABLE IF NOT EXISTS receiver(
  business_key TEXT PRIMARY KEY, message TEXT, acknowledgement TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS timeline(
  id INTEGER PRIMARY KEY, ref TEXT REFERENCES receipt, action TEXT, fingerprint TEXT,
  recorded TEXT DEFAULT CURRENT_TIMESTAMP);
