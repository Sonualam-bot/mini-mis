-- Raw rows exactly as received, so any figure can be traced back to its source file.
CREATE TABLE IF NOT EXISTS raw_record (
    source TEXT NOT NULL CHECK (source IN ('sap','tally','bank')),
    record_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (source, record_id)
);
CREATE TABLE IF NOT EXISTS party (
    party_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer','vendor')),
    tds_percent REAL                     -- learned from the party's own payments
);
-- How each spelling found in Tally or the bank was resolved.
CREATE TABLE IF NOT EXISTS party_alias (
    alias TEXT PRIMARY KEY,
    party_id TEXT REFERENCES party(party_id),
    score REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS invoice (
    doc_no TEXT PRIMARY KEY,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('Sales','Purchase')),
    party_id TEXT NOT NULL REFERENCES party(party_id),
    reference TEXT NOT NULL,
    posting_date TEXT NOT NULL,
    due_date TEXT,
    net INTEGER NOT NULL, gst INTEGER NOT NULL, gross INTEGER NOT NULL   -- paise
);
CREATE INDEX IF NOT EXISTS ix_invoice_party ON invoice(party_id, posting_date);
CREATE INDEX IF NOT EXISTS ix_invoice_month ON invoice(doc_type, posting_date);
CREATE TABLE IF NOT EXISTS voucher (
    voucher_no TEXT PRIMARY KEY,
    vtype TEXT NOT NULL,
    vdate TEXT NOT NULL,
    ledger TEXT NOT NULL,
    narration TEXT NOT NULL,
    amount INTEGER NOT NULL,             -- paise, + is money in, - is money out
    party_id TEXT REFERENCES party(party_id),
    kind TEXT NOT NULL                   -- 'party', or salary / gst / rent / charges ...
);
CREATE INDEX IF NOT EXISTS ix_voucher_match ON voucher(amount, vdate);
CREATE INDEX IF NOT EXISTS ix_voucher_party ON voucher(party_id, vdate);
CREATE TABLE IF NOT EXISTS bank_line (
    txn_id TEXT PRIMARY KEY,
    seq INTEGER NOT NULL,                -- order on the statement
    txn_date TEXT NOT NULL,
    value_date TEXT,
    description TEXT NOT NULL,
    bank_ref TEXT,
    amount INTEGER NOT NULL,             -- paise, + is money in, - is money out
    balance INTEGER NOT NULL,
    party_id TEXT REFERENCES party(party_id),
    kind TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bank_match ON bank_line(amount, txn_date);
CREATE INDEX IF NOT EXISTS ix_bank_date ON bank_line(txn_date, seq);
-- Results. Rebuilt on every run from the tables above.
CREATE TABLE IF NOT EXISTS link (
    left_source TEXT NOT NULL, left_id TEXT NOT NULL,
    right_source TEXT NOT NULL, right_id TEXT NOT NULL,
    match_id TEXT NOT NULL, match_type TEXT NOT NULL CHECK (match_type IN ('exact','fuzzy','review')),
    confidence REAL NOT NULL, rule TEXT NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY (left_source, left_id, right_source, right_id)
);
CREATE INDEX IF NOT EXISTS ix_link_right ON link(right_source, right_id);
CREATE TABLE IF NOT EXISTS exception (
    source TEXT NOT NULL, record_id TEXT NOT NULL,
    exception_type TEXT NOT NULL CHECK (exception_type IN ('unmatched','duplicate','amount_mismatch','needs_review')),
    note TEXT NOT NULL,
    PRIMARY KEY (source, record_id)      -- at most one exception per record
);
CREATE TABLE IF NOT EXISTS mis_month (month TEXT PRIMARY KEY, figures TEXT NOT NULL);
