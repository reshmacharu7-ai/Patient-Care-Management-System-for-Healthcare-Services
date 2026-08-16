-- IPCMS+ Milestone 4 (follow-up) migration: doctor personal/contact email
-- Adds `contact_email` to the existing `doctors` table so a doctor's
-- personal/contact email (where SMTP credentials are delivered) can be
-- stored separately from `users.email` (the doctor's account/login email,
-- unique, unchanged, still used for authentication).
--
-- Safe to run against your existing patient_care_db -- ADDS a column only,
-- no existing table/data is touched or dropped. Also auto-applied by
-- database/db.py's init_database() on next app start; run this by hand
-- only if you disable that auto-migration or prefer to run it yourself.

USE patient_care_db;

ALTER TABLE doctors
    ADD COLUMN IF NOT EXISTS contact_email VARCHAR(255) NULL AFTER user_id;
