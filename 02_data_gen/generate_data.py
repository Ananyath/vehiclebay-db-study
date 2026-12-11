import random
import sys
from datetime import datetime, timedelta
import psycopg2
from psycopg2.extras import execute_values
from faker import Faker

SEED = 42
random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

SCALE = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
NUM_CUSTOMERS = max(1000, SCALE // 5)
NUM_VEHICLES = max(1500, SCALE // 3)
NUM_MECHANICS = 50

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vb_common import connect
if not 1 <= SCALE <= 5000000:
    raise ValueError("Scale must be between 1 and 5000000")
conn = connect()
cur = conn.cursor()

cur.execute("SELECT COUNT(*) FROM customers")
if cur.fetchone()[0]:
    raise SystemExit("Database is not empty. Use run_study.py for a fresh isolated dataset.")
print(f"Generating dataset for SCALE = {SCALE} service records...")

# 1. Service Types
services = [
    ("Oil Change", 79.99, 45),
    ("Brake Pad Replacement", 249.99, 90),
    ("Tire Rotation", 49.99, 30),
    ("Engine Diagnostics", 129.99, 60),
    ("Battery Replacement", 189.99, 40),
    ("Transmission Flush", 299.99, 120),
]
execute_values(cur, "INSERT INTO service_types (service_name, base_cost, est_duration_mins) VALUES %s ON CONFLICT DO NOTHING", services)

# 2. Mechanics
mechanics = [(fake.name(), random.choice(["Engine", "Brakes", "Electrical", "General"]), round(random.uniform(35, 75), 2)) for _ in range(NUM_MECHANICS)]
execute_values(cur, "INSERT INTO mechanics (full_name, specialty, hourly_rate) VALUES %s", mechanics)

# 3. Customers
customers = [(fake.name(), f"user{i}_{fake.email()}", fake.numerify("###-###-####")) for i in range(NUM_CUSTOMERS)]
execute_values(cur, "INSERT INTO customers (full_name, email, phone) VALUES %s", customers)

# 4. Vehicles
makes_models = [("Toyota", "Camry"), ("Honda", "Civic"), ("Ford", "F-150"), ("Hyundai", "Elantra"), ("Mazda", "CX-5")]
vehicles = []
for i in range(NUM_VEHICLES):
    make, model = random.choice(makes_models)
    vehicles.append((random.randint(1, NUM_CUSTOMERS), f"1HGCM82633A{i:06d}"[:17], make, model, random.randint(2005, 2026)))
execute_values(cur, "INSERT INTO vehicles (customer_id, vin, make, model, model_year) VALUES %s", vehicles)

# 5. Service History & Payments
start_date = datetime(2023, 1, 1)
for batch_start in range(0, SCALE, 10000):
    batch_size = min(10000, SCALE - batch_start)
    hist_rows = []
    for _ in range(batch_size):
        s_date = start_date + timedelta(days=random.randint(0, 1430))
        hist_rows.append((
            random.randint(1, NUM_VEHICLES),
            random.randint(1, NUM_MECHANICS),
            random.randint(1, len(services)),
            s_date.date(),
            random.randint(10000, 220000),
            "Routine service completed."
        ))
    inserted_ids = execute_values(
        cur,
        "INSERT INTO service_history (vehicle_id, mechanic_id, service_type_id, service_date, mileage_at_service, notes) VALUES %s RETURNING history_id, service_type_id, service_date",
        hist_rows,
        fetch=True
    )
    pay_rows = [
        (h_id, services[st_id - 1][1], random.choice(["CARD", "CASH", "TRANSFER"]), datetime.combine(s_dt, datetime.min.time()))
        for (h_id, st_id, s_dt) in inserted_ids
    ]
    execute_values(cur, "INSERT INTO payments (history_id, amount, payment_method, paid_at) VALUES %s", pay_rows)

# Fixed one-hour slots, distributed over 50 mechanics and days.
for offset in range(0, SCALE, 10000):
    rows = []
    for i in range(offset, min(offset + 10000, SCALE)):
        start = datetime(2026, 11, 15, 8) + timedelta(days=i // 400, hours=(i // 50) % 8)
        rows.append((1 + i % NUM_VEHICLES, 1 + i % 50, 1 + i % len(services), start, start + timedelta(hours=1), "SCHEDULED" if i % 5 != 0 else "COMPLETED"))
    execute_values(cur, "INSERT INTO appointments (vehicle_id, mechanic_id, service_type_id, start_time, end_time, status) VALUES %s", rows)
conn.commit()
cur.close()
conn.close()
print("Done!")