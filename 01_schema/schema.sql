-- Enable extension needed later for time-overlap prevention
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) UNIQUE NOT NULL,
    phone VARCHAR(20) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE vehicles (
    vehicle_id SERIAL PRIMARY KEY,
    customer_id INT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    vin VARCHAR(17) UNIQUE NOT NULL,
    make VARCHAR(50) NOT NULL,
    model VARCHAR(50) NOT NULL,
    model_year INT CHECK (model_year >= 1980 AND model_year <= 2027)
);

CREATE TABLE mechanics (
    mechanic_id SERIAL PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    specialty VARCHAR(80),
    hourly_rate NUMERIC(8,2) CHECK (hourly_rate > 0)
);

CREATE TABLE service_types (
    service_type_id SERIAL PRIMARY KEY,
    service_name VARCHAR(100) UNIQUE NOT NULL,
    base_cost NUMERIC(8,2) CHECK (base_cost >= 0),
    est_duration_mins INT CHECK (est_duration_mins > 0)
);

CREATE TABLE appointments (
    appointment_id SERIAL PRIMARY KEY,
    vehicle_id INT NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    mechanic_id INT NOT NULL REFERENCES mechanics(mechanic_id) ON DELETE RESTRICT,
    service_type_id INT NOT NULL REFERENCES service_types(service_type_id),
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED', 'COMPLETED', 'CANCELLED')),
    CHECK (end_time > start_time)
);

CREATE TABLE service_history (
    history_id SERIAL PRIMARY KEY,
    appointment_id INT UNIQUE REFERENCES appointments(appointment_id),
    vehicle_id INT NOT NULL REFERENCES vehicles(vehicle_id),
    mechanic_id INT NOT NULL REFERENCES mechanics(mechanic_id),
    service_type_id INT NOT NULL REFERENCES service_types(service_type_id),
    service_date DATE NOT NULL,
    mileage_at_service INT CHECK (mileage_at_service >= 0),
    notes TEXT
);

CREATE TABLE payments (
    payment_id SERIAL PRIMARY KEY,
    history_id INT UNIQUE NOT NULL REFERENCES service_history(history_id),
    amount NUMERIC(10,2) NOT NULL CHECK (amount >= 0),
    payment_method VARCHAR(30) CHECK (payment_method IN ('CARD', 'CASH', 'TRANSFER')),
    paid_at TIMESTAMP NOT NULL
);
-- A linked history record must refer to the same vehicle, mechanic and service.
ALTER TABLE appointments ADD UNIQUE (appointment_id, vehicle_id, mechanic_id, service_type_id);
ALTER TABLE service_history ADD FOREIGN KEY (appointment_id, vehicle_id, mechanic_id, service_type_id)
REFERENCES appointments (appointment_id, vehicle_id, mechanic_id, service_type_id);
