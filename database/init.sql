
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    object_key VARCHAR(512) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'UPLOADED'
        CHECK (status IN (
            'UPLOADED',
            'QUEUED',
            'PROCESSING',
            'COMPLETED',
            'FAILED'
        )),
    extracted_text TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    processing_started_at TIMESTAMPTZ,
    processing_finished_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_documents_status
    ON documents (status);

CREATE INDEX IF NOT EXISTS ix_documents_created_at
    ON documents (created_at DESC);
