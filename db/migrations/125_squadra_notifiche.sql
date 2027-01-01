-- 01/01: «di' a Beppe che...» arriva come notifica anche al collega con la pagina chiusa. Il telefono iscritto è della persona (NULL = del titolare) e vale finché
-- vale l'accesso con cui si è iscritta. Idempotente.
ALTER TABLE studio_push ADD COLUMN IF NOT EXISTS persona_id BIGINT REFERENCES studio_persone(id) ON DELETE CASCADE;
ALTER TABLE studio_push ADD COLUMN IF NOT EXISTS sessione   TEXT;
