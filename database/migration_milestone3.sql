-- IPCMS+ Milestone 3 migration: pharmacy CRUD extensions
-- Adds brand_name + expiry_date to the existing `medicines` table.
-- Safe to run against your existing patient_care_db -- ADDS columns only,
-- nothing existing is touched. Also auto-applied by database/db.py's
-- init_database() on next app start (SQLAlchemy create_all only creates
-- missing tables, so for an EXISTING medicines table you may need to run
-- this by hand once if the columns don't already exist).

USE patient_care_db;

ALTER TABLE medicines
    ADD COLUMN IF NOT EXISTS brand_name VARCHAR(160) NULL AFTER generic_name,
    ADD COLUMN IF NOT EXISTS expiry_date DATE NULL AFTER low_stock_threshold;
