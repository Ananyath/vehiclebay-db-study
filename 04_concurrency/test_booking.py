import sys
import time
from concurrent.futures import ThreadPoolExecutor
import psycopg2

CLIENTS = int(sys.argv[1]) if len(sys.argv) > 1 else 32
MODE = sys.argv[2] if len(sys.argv) > 2 else "unsafe"  # "unsafe", "for_update", or "serializable"

def attempt_booking(client_num):
    conn = psycopg2.connect(
        dbname="vehiclebay", user="postgres", password="adminpassword", host="localhost", port="5432"
    )
    if MODE == "serializable":
        conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_SERIALIZABLE)
    cur = conn.cursor()
    try:
        if MODE == "for_update":
            # Lock the mechanic row so other clients wait their turn
            cur.execute("SELECT mechanic_id FROM mechanics WHERE mechanic_id = 1 FOR UPDATE;")

        # Check if Mechanic #1 already has an overlapping booking
        cur.execute("""
            SELECT COUNT(*) FROM appointments
            WHERE mechanic_id = 1
              AND start_time < '2026-12-01 11:00:00'
              AND end_time > '2026-12-01 10:00:00'
              AND status = 'SCHEDULED';
        """)
        conflicts = cur.fetchone()[0]

        if conflicts == 0:
            time.sleep(0.02)  # Simulates app delay between checking and saving
            cur.execute("""
                INSERT INTO appointments (vehicle_id, mechanic_id, service_type_id, start_time, end_time)
                VALUES (1, 1, 1, '2026-12-01 10:00:00', '2026-12-01 11:00:00');
            """)
            conn.commit()
            return "BOOKED"
        conn.rollback()
        return "REJECTED_FULL"
    except Exception:
        conn.rollback()
        return "ERROR_CONFLICT"
    finally:
        cur.close()
        conn.close()

start_t = time.perf_counter()
with ThreadPoolExecutor(max_workers=CLIENTS) as executor:
    results = list(executor.map(attempt_booking, range(CLIENTS)))
elapsed_ms = (time.perf_counter() - start_t) * 1000

print(
    f"Mode={MODE} | Clients={CLIENTS} | Booked={results.count('BOOKED')} | "
    f"Rejected={results.count('REJECTED_FULL')} | Errors={results.count('ERROR_CONFLICT')} | "
    f"TotalTime={elapsed_ms:.1f}ms"
)