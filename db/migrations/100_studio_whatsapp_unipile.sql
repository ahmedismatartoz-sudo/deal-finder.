-- 14/12: WhatsApp del salone tramite Unipile (collegato con il QR, Jarvis scrive e legge senza il PC acceso).
-- Solo aggiunte. Il profilo WhatsApp sta in studio_connect_account (canale 'whatsapp', remoto = account Unipile);
-- il collegamento usa lo stesso link a due conferme della casella email (studio_posta_unipile_link), con il canale.
ALTER TABLE studio_posta_unipile_link ADD COLUMN IF NOT EXISTS canale TEXT NOT NULL DEFAULT 'email';

-- il webhook di Unipile cerca il salone dall'account (canale + id remoto)
CREATE INDEX IF NOT EXISTS studio_connect_account_remoto ON studio_connect_account (canale, remoto);
