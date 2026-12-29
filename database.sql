-- ============================================================================
-- Online Complaint Management System (OCMS)
-- Database schema + sample data for MySQL 8.x
--
-- How to run (DBeaver on macOS):
--   1. Open DBeaver and connect to your local MySQL server
--      (host: localhost, port: 3306, user: root, your password).
--   2. Open this file (File > Open File...) or paste it into a new SQL Editor.
--   3. Run the whole script:  Alt+X  (or "Execute SQL Script").
--
-- How to run (terminal):
--   mysql -u root -p < database.sql
--
-- The script is safe to run more than once. It does not drop existing tables
-- or delete existing rows.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS online_complaint_management
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE online_complaint_management;

-- ----------------------------------------------------------------------------
-- 1. users: normal users and administrators
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(150) NOT NULL,
  mobile        VARCHAR(15)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('user', 'admin') NOT NULL DEFAULT 'user',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email),
  KEY idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. categories: complaint categories managed by the admin
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  category_name VARCHAR(80)  NOT NULL,
  description   VARCHAR(255) NULL,
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_categories_name (category_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. complaints: one row per complaint
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS complaints (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  reference_number VARCHAR(20)  NOT NULL,
  user_id          INT UNSIGNED NOT NULL,
  subject          VARCHAR(150) NOT NULL,
  category_id      INT UNSIGNED NOT NULL,
  description      TEXT         NOT NULL,
  status           ENUM('Submitted', 'Under Review', 'In Progress', 'Resolved', 'Closed')
                   NOT NULL DEFAULT 'Submitted',
  admin_remarks    TEXT         NULL,
  resolution_details TEXT       NULL,
  created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  resolved_at      DATETIME NULL DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_complaints_reference (reference_number),
  KEY idx_complaints_user (user_id),
  KEY idx_complaints_category (category_id),
  KEY idx_complaints_status (status),
  KEY idx_complaints_created (created_at),
  CONSTRAINT fk_complaints_user
    FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_complaints_category
    FOREIGN KEY (category_id) REFERENCES categories (id)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. complaint_history: audit trail of every change to a complaint
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS complaint_history (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  complaint_id    INT UNSIGNED NOT NULL,
  previous_status ENUM('Submitted', 'Under Review', 'In Progress', 'Resolved', 'Closed') NULL DEFAULT NULL,
  new_status      ENUM('Submitted', 'Under Review', 'In Progress', 'Resolved', 'Closed') NULL DEFAULT NULL,
  remarks         TEXT NULL,
  updated_by      INT UNSIGNED NOT NULL,
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_history_complaint (complaint_id),
  KEY idx_history_updated_by (updated_by),
  CONSTRAINT fk_history_complaint
    FOREIGN KEY (complaint_id) REFERENCES complaints (id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_history_user
    FOREIGN KEY (updated_by) REFERENCES users (id)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- Sample complaint categories (ignored if they already exist)
-- ----------------------------------------------------------------------------
INSERT IGNORE INTO categories (category_name, description) VALUES
  ('Technical Support', 'Website, login, application errors and other technical problems'),
  ('Billing', 'Wrong charges, payment failures, refunds and invoices'),
  ('Service Quality', 'Poor service, delays and staff behaviour'),
  ('Facilities', 'Building, equipment, cleanliness and maintenance issues'),
  ('Security', 'Safety, privacy and security concerns'),
  ('Other', 'Any complaint that does not fit the categories above');
