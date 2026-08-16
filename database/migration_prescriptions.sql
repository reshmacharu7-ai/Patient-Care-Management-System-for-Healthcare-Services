-- IPCMS+ migration: E-Prescription + Medicine Pharmacy module
-- Safe to run against your existing patient_care_db -- only ADDS new
-- tables, nothing existing is touched. Run inside your database
-- (USE patient_care_db; then paste this), or just start the app --
-- database/db.py's init_database() creates these automatically too.

USE patient_care_db;

CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER NOT NULL AUTO_INCREMENT,
    name VARCHAR(160) NOT NULL,
    generic_name VARCHAR(160),
    category VARCHAR(80),
    description TEXT,
    dosage_form VARCHAR(40),
    strength VARCHAR(40),
    image_url VARCHAR(255),
    stock INTEGER DEFAULT 0,
    price NUMERIC(10, 2),
    manufacturer VARCHAR(120),
    low_stock_threshold INTEGER DEFAULT 20,
    is_active BOOL DEFAULT TRUE,
    created_at DATETIME,
    PRIMARY KEY (id),
    INDEX idx_medicine_name (name),
    INDEX idx_medicine_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS prescriptions (
    id INTEGER NOT NULL AUTO_INCREMENT,
    code VARCHAR(20) UNIQUE,
    patient_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,
    appointment_id INTEGER,
    diagnosis VARCHAR(255),
    advice TEXT,
    doctor_notes TEXT,
    status VARCHAR(20) DEFAULT 'active',
    issued_at DATETIME,
    valid_until DATE,
    PRIMARY KEY (id),
    FOREIGN KEY (patient_id) REFERENCES users(id),
    FOREIGN KEY (doctor_id) REFERENCES doctors(id),
    FOREIGN KEY (appointment_id) REFERENCES appointments(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS prescription_items (
    id INTEGER NOT NULL AUTO_INCREMENT,
    prescription_id INTEGER NOT NULL,
    medicine_id INTEGER,
    medicine_name VARCHAR(160) NOT NULL,
    dosage VARCHAR(60),
    frequency VARCHAR(60),
    duration VARCHAR(60),
    quantity INTEGER,
    timing VARCHAR(120),
    instructions VARCHAR(255),
    PRIMARY KEY (id),
    FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
