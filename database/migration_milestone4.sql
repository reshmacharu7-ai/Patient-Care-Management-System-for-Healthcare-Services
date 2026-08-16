-- IPCMS+ Milestone 4 migration: chat upload persistence
-- Adds attachment_name / attachment_path / attachment_type to the existing
-- `chat_messages` table (Part 3 of the Milestone 4 brief: uploaded files
-- must remain visually attached to the chat turn they were sent on, even
-- after a rerun / refresh / re-login).
--
-- Safe to run against your existing patient_care_db -- ADDS columns only,
-- no existing table/data is touched or dropped. Also auto-applied by
-- database/db.py's init_database() on next app start; run this by hand
-- only if you disable that auto-migration or prefer to run it yourself.

USE patient_care_db;

ALTER TABLE chat_messages
    ADD COLUMN IF NOT EXISTS attachment_name VARCHAR(255) NULL AFTER content,
    ADD COLUMN IF NOT EXISTS attachment_path VARCHAR(500) NULL AFTER attachment_name,
    ADD COLUMN IF NOT EXISTS attachment_type VARCHAR(20)  NULL AFTER attachment_path;
