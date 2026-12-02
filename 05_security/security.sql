-- 1. Create a restricted role for the VehicleBay application (Least Privilege)
DROP ROLE IF EXISTS vehiclebay_app;
CREATE ROLE vehiclebay_app LOGIN PASSWORD 'app_secret_pass';

-- Grant only the minimum permissions needed to operate the app (NO DELETE allowed)
GRANT CONNECT ON DATABASE vehiclebay TO vehiclebay_app;
GRANT USAGE ON SCHEMA public TO vehiclebay_app;
GRANT SELECT, INSERT, UPDATE ON customers, vehicles, appointments, service_history, payments TO vehiclebay_app;
GRANT SELECT ON mechanics, service_types TO vehiclebay_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vehiclebay_app;

-- 2. Create an Audit Log table to track sensitive payment changes
-- [CHANGED]: Added DROP TABLE so re-running updates the column definition, and switched current_user -> session_user
DROP TABLE IF EXISTS payment_audit_log;
CREATE TABLE payment_audit_log (
    audit_id SERIAL PRIMARY KEY,
    payment_id INT,
    action_type VARCHAR(10),
    old_amount NUMERIC(10,2),
    new_amount NUMERIC(10,2),
    changed_by TEXT DEFAULT session_user,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Create a Trigger Function to automatically log every INSERT or UPDATE on payments
-- [CHANGED]: Added SECURITY DEFINER so the trigger can write to payment_audit_log without giving vehiclebay_app direct write access
CREATE OR REPLACE FUNCTION log_payment_changes() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO payment_audit_log (payment_id, action_type, new_amount)
        VALUES (NEW.payment_id, 'INSERT', NEW.amount);
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO payment_audit_log (payment_id, action_type, old_amount, new_amount)
        VALUES (NEW.payment_id, 'UPDATE', OLD.amount, NEW.amount);
        RETURN NEW;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_payment_audit ON payments;
CREATE TRIGGER trg_payment_audit
AFTER INSERT OR UPDATE ON payments
FOR EACH ROW EXECUTE FUNCTION log_payment_changes();