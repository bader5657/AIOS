-- Pengetahuan I4 (migration 0042): documents and their parts are added once; a document is only hidden.
GRANT SELECT, INSERT ON knowledge_documents TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON knowledge_parts TO aios_goods_receipt_runtime;
GRANT UPDATE (hidden_at, hidden_by_actor_reference) ON knowledge_documents TO aios_goods_receipt_runtime;
-- Ringkasan DK4 (migration 0043): the local AI's summary is filled in once per document.
GRANT UPDATE (summary, summarized_at) ON knowledge_documents TO aios_goods_receipt_runtime;
