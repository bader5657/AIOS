-- Reverses 0043_knowledge_summary.up.sql. Removes the kept summaries (the documents stay); Owner approval only.
ALTER TABLE knowledge_documents DROP COLUMN summary, DROP COLUMN summarized_at;
