ALTER TABLE action_audit_logs ADD COLUMN IF NOT EXISTS api_key_id VARCHAR;
CREATE INDEX IF NOT EXISTS ix_action_audit_logs_api_key_id ON action_audit_logs (api_key_id);
CREATE INDEX IF NOT EXISTS idx_action_audit_logs_key_created_at ON action_audit_logs (api_key_id, created_at);
CREATE INDEX IF NOT EXISTS idx_action_audit_logs_workflow_created_at ON action_audit_logs (workflow_id, created_at);
