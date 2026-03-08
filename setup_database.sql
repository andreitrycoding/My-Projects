-- ============================================================
-- ID Management System — Database Setup
-- Systems: WindChill, Box, PMS, Administrator(MES),
--          Office Account(MES), Production(MES),
--          Administrator(PMS), SAP APO, SAP BW, SAP S4,
--          R3D, GMMS(Admin), GMMS, Workflow
--
-- Run in pgAdmin:
--   1. Create database: id_management_db
--   2. Open Query Tool → run this entire file (F5)
-- ============================================================

-- ─── Admins ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS admins (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(50)  UNIQUE NOT NULL,
    password_hash VARCHAR(512) NOT NULL,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(100),
    role          VARCHAR(20)  DEFAULT 'admin' CHECK (role IN ('admin','superadmin')),
    is_active     BOOLEAN      DEFAULT TRUE,
    created_at    TIMESTAMPTZ  DEFAULT NOW(),
    last_login    TIMESTAMPTZ
);

-- ─── Users ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id          SERIAL PRIMARY KEY,
    full_name   VARCHAR(150) NOT NULL,
    global_id   VARCHAR(50)  UNIQUE NOT NULL,
    adid        VARCHAR(100),
    email       VARCHAR(100),
    section     VARCHAR(100),
    user_type   VARCHAR(50)  DEFAULT 'Normal User',
    is_active   BOOLEAN      DEFAULT TRUE,
    created_at  TIMESTAMPTZ  DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  DEFAULT NOW()
);

-- ─── User IDs ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS user_ids (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER     REFERENCES users(id) ON DELETE CASCADE,
    system     VARCHAR(50) NOT NULL CHECK (system IN (
                   'WindChill','Box','PMS',
                   'Administrator(MES)','Office Account(MES)','Production(MES)',
                   'Administrator(PMS)',
                   'SAP APO','SAP BW','SAP S4',
                   'R3D','GMMS(Admin)','GMMS','Workflow'
               )),
    system_id  VARCHAR(100) NOT NULL,
    is_active  BOOLEAN      DEFAULT TRUE,
    created_by INTEGER      REFERENCES admins(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ  DEFAULT NOW(),
    updated_at TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (user_id, system)
);

-- ─── Audit Log ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_log (
    id         SERIAL PRIMARY KEY,
    admin_id   INTEGER     REFERENCES admins(id) ON DELETE SET NULL,
    action     VARCHAR(50) NOT NULL,
    table_name VARCHAR(50),
    record_id  INTEGER,
    details    TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ─── App Settings ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS app_settings (
    key        VARCHAR(100) PRIMARY KEY,
    value      TEXT         NOT NULL,
    updated_at TIMESTAMPTZ  DEFAULT NOW()
);

-- ─── Auto-update trigger ───────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_users_updated ON users;
CREATE TRIGGER trg_users_updated
    BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at();

DROP TRIGGER IF EXISTS trg_user_ids_updated ON user_ids;
CREATE TRIGGER trg_user_ids_updated
    BEFORE UPDATE ON user_ids FOR EACH ROW EXECUTE FUNCTION update_updated_at();

DROP TRIGGER IF EXISTS trg_settings_updated ON app_settings;
CREATE TRIGGER trg_settings_updated
    BEFORE UPDATE ON app_settings FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ─── Indexes ───────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_user_ids_system      ON user_ids(system);
CREATE INDEX IF NOT EXISTS idx_user_ids_user_id     ON user_ids(user_id);
CREATE INDEX IF NOT EXISTS idx_users_global_id      ON users(global_id);
CREATE INDEX IF NOT EXISTS idx_users_adid           ON users(adid);
CREATE INDEX IF NOT EXISTS idx_audit_log_admin_id   ON audit_log(admin_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at DESC);

-- ─── Default Settings ──────────────────────────────────────────
INSERT INTO app_settings (key, value) VALUES
    ('app_name',      'IDM System'),
    ('app_tagline',   'Identity Management Platform'),
    ('accent_color',  '#00c2ff'),
    ('primary_color', '#0f4c81'),
    ('logo_icon',     'fa-id-card'),
    ('date_format',   '%b %d, %Y'),
    ('company_name',  'Your Company'),
    ('items_per_page','20'),
    ('theme_mode',    'dark')
ON CONFLICT (key) DO NOTHING;

-- ─── Superadmin: admin / Admin@123 ─────────────────────────────
-- Generate hash:
--   python -c "import hashlib; print(hashlib.sha256('Admin@123'.encode()).hexdigest())"
-- Paste result below. Auto-upgrades to PBKDF2 on first login.
INSERT INTO admins (username, password_hash, full_name, email, role, is_active)
VALUES (
    'admin', 'PUT_YOUR_HASH_HERE',
    'System Administrator', 'admin@company.com', 'superadmin', TRUE
) ON CONFLICT (username) DO UPDATE
    SET password_hash = EXCLUDED.password_hash, is_active=TRUE, role='superadmin';

-- ─── Superadmin: lunaan / Lunaan@123 ───────────────────────────
INSERT INTO admins (username, password_hash, full_name, email, role, is_active)
VALUES (
    'lunaan',
    'pbkdf2:sha256:d4689d087ad1c58da518590edadd6299:632324fd649dfd653aa2c9c001721fba70f3ae580cf051e8804cac64d46074fb',
    'Lunaan', 'lunaan@company.com', 'superadmin', TRUE
) ON CONFLICT (username) DO UPDATE
    SET password_hash=EXCLUDED.password_hash, is_active=TRUE, role='superadmin';

-- ─── Sample Users ──────────────────────────────────────────────
INSERT INTO users (full_name, global_id, email, section, user_type) VALUES
    ('Daisuke Nakayama','nakayada','daisuke.nakayama@company.com','Engineering','Normal User'),
    ('Yutaka Nishida',  'nishidyt','yutaka.nishida@company.com',  NULL,         'Normal User'),
    ('Alpie Hatulan',   'hatulaal','alpie.hatulan@company.com',   'IQC/SQC',    'Normal User'),
    ('Anna Brown',      'brownann','anna.brown@company.com',      'Quality',    'Normal User')
ON CONFLICT (global_id) DO NOTHING;

-- ─── Sample System IDs ─────────────────────────────────────────
INSERT INTO user_ids (user_id, system, system_id, created_by)
SELECT u.id, s.system, s.system_id, 1
FROM users u
JOIN (VALUES
    ('nakayada','WindChill',          'WC-nakayada-001'),
    ('nakayada','SAP APO',            'SAPAPO-nakayada-001'),
    ('nakayada','SAP S4',             'SAPS4-nakayada-001'),
    ('nishidyt','Box',                'BOX-nishidyt-002'),
    ('nishidyt','Administrator(MES)', 'ADMES-nishidyt-002'),
    ('nishidyt','GMMS',               'GMMS-nishidyt-002'),
    ('hatulaal','PMS',                'PMS-hatulaal-003'),
    ('hatulaal','Production(MES)',    'PRODMES-hatulaal-003'),
    ('hatulaal','SAP BW',             'SAPBW-hatulaal-003'),
    ('brownann','Workflow',           'WF-brownann-004'),
    ('brownann','GMMS(Admin)',        'GMMSA-brownann-004'),
    ('brownann','R3D',                'R3D-brownann-004')
) AS s(gid, system, system_id) ON u.global_id = s.gid
ON CONFLICT (user_id, system) DO NOTHING;

-- ══════════════════════════════════════════════════════════════
-- MIGRATION GUIDE (existing database upgrade)
-- Run these steps IN ORDER if upgrading from old schema:
-- ══════════════════════════════════════════════════════════════

-- STEP 1 ─ Rename old columns (skip if already done)
-- ALTER TABLE users RENAME COLUMN employee_id TO global_id;
-- ALTER TABLE users RENAME COLUMN department  TO section;
-- ALTER TABLE users ADD COLUMN IF NOT EXISTS user_type VARCHAR(50) DEFAULT 'Normal User';

-- STEP 2 ─ Remove SAP and MES data PERMANENTLY
-- DELETE FROM user_ids WHERE system IN ('SAP', 'MES');

-- STEP 3 ─ Drop old constraint, add new one with all 14 systems
-- ALTER TABLE user_ids DROP CONSTRAINT IF EXISTS user_ids_system_check;
-- ALTER TABLE user_ids ADD CONSTRAINT user_ids_system_check CHECK (system IN (
--     'WindChill','Box','PMS',
--     'Administrator(MES)','Office Account(MES)','Production(MES)',
--     'Administrator(PMS)',
--     'SAP APO','SAP BW','SAP S4',
--     'R3D','GMMS(Admin)','GMMS','Workflow'
-- ));

-- STEP 4 ─ Fix indexes
-- DROP INDEX IF EXISTS idx_users_employee_id;
-- CREATE INDEX IF NOT EXISTS idx_users_global_id ON users(global_id);

-- ─── Verify ────────────────────────────────────────────────────
SELECT 'admins'        AS tbl, COUNT(*) AS rows FROM admins       UNION ALL
SELECT 'users',        COUNT(*) FROM users                         UNION ALL
SELECT 'user_ids',     COUNT(*) FROM user_ids                      UNION ALL
SELECT 'audit_log',    COUNT(*) FROM audit_log                     UNION ALL
SELECT 'app_settings', COUNT(*) FROM app_settings;
