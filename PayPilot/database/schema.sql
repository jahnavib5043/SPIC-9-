-- PayPilot MySQL Schema (also compatible with SQLite via SQLAlchemy ORM)
CREATE DATABASE IF NOT EXISTS paypilot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE paypilot;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    monthly_income DOUBLE NULL,
    fixed_expenses DOUBLE NULL,
    emergency_fund DOUBLE NULL,
    monthly_budget DOUBLE NULL,
    savings_goal DOUBLE NULL,
    current_streak INT NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS receipts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    shop_name VARCHAR(200) NOT NULL,
    total_amount DOUBLE NOT NULL,
    tax_amount DOUBLE NOT NULL DEFAULT 0.0,
    bill_date DATE NULL,
    items JSON NULL,
    image_reference VARCHAR(500) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_receipts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount DOUBLE NOT NULL,
    category VARCHAR(80) NOT NULL DEFAULT 'Other',
    merchant VARCHAR(200) NOT NULL,
    payment_method VARCHAR(60) NOT NULL DEFAULT 'UPI',
    transaction_date DATE NOT NULL,
    notes TEXT NULL,
    is_recurring BOOLEAN NOT NULL DEFAULT FALSE,
    receipt_id INT NULL,
    tx_type VARCHAR(16) NULL DEFAULT 'DEBIT',
    reference_id VARCHAR(120) NULL,
    owner_type VARCHAR(16) NULL DEFAULT NULL,
    ledger_person_id INT NULL,
    split_percent DOUBLE NOT NULL DEFAULT 50.0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tx_user_date (user_id, transaction_date),
    INDEX idx_tx_reference (reference_id),
    CONSTRAINT fk_tx_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_tx_receipt FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS bank_accounts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    bank_name VARCHAR(120) NOT NULL,
    account_number_mask VARCHAR(32) NOT NULL,
    account_type VARCHAR(40) NOT NULL DEFAULT 'Savings',
    ifsc_code VARCHAR(20) NULL,
    upi_id VARCHAR(120) NULL,
    balance DOUBLE NOT NULL DEFAULT 0.0,
    last_synced DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_bank_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS merchant_category_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    merchant_name VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    is_custom BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_mcr_user_merchant (user_id, merchant_name),
    CONSTRAINT fk_mcr_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_categories (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(50) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_cat (user_id, name),
    CONSTRAINT fk_ucat_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sms_transaction_queue (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    sender_id VARCHAR(40) NOT NULL,
    raw_message TEXT NOT NULL,
    amount DOUBLE NULL,
    tx_type VARCHAR(16) NULL,
    merchant VARCHAR(200) NULL,
    category VARCHAR(80) NULL,
    payment_method VARCHAR(60) NULL DEFAULT 'UPI',
    reference_id VARCHAR(120) NULL,
    account_mask VARCHAR(32) NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    needs_confirmation BOOLEAN NOT NULL DEFAULT TRUE,
    transaction_date DATE NULL,
    review_reason VARCHAR(255) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_sms_user_status (user_id, status),
    INDEX idx_sms_ref (reference_id),
    CONSTRAINT fk_sms_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS budgets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category VARCHAR(80) NOT NULL,
    limit_amount DOUBLE NOT NULL,
    alerts_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    month_year VARCHAR(7) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_budget_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS affordability_goals (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    item_name VARCHAR(200) NOT NULL,
    target_amount DOUBLE NOT NULL,
    saved_amount DOUBLE NOT NULL DEFAULT 0.0,
    target_months INT NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    notes TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_aff_goal_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS affordability_reminders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    item_name VARCHAR(200) NOT NULL,
    price DOUBLE NOT NULL,
    remind_at DATETIME NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_aff_rem_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS habit_score_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    score INT NOT NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_habit_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS predictions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    projected_month_end DOUBLE NOT NULL,
    projected_weekly DOUBLE NOT NULL,
    risk_level VARCHAR(20) NOT NULL,
    warning_message TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_pred_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS savingstips (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category VARCHAR(80) NOT NULL,
    tip_text TEXT NOT NULL,
    estimated_saving DOUBLE NOT NULL DEFAULT 0.0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_tips_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chathistory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    role VARCHAR(20) NOT NULL,
    message TEXT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_chat_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ledger_people (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(120) NOT NULL,
    opening_balance DOUBLE NOT NULL DEFAULT 0.0,
    opening_date DATE NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ledger_rules (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    ledger_person_id INT NOT NULL,
    match_type VARCHAR(20) NOT NULL DEFAULT 'MERCHANT',
    match_value VARCHAR(200) NOT NULL,
    owner_type VARCHAR(16) NOT NULL DEFAULT 'PERSON',
    split_percent DOUBLE NOT NULL DEFAULT 50.0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_lr_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_lr_person FOREIGN KEY (ledger_person_id) REFERENCES ledger_people(id) ON DELETE CASCADE
);

