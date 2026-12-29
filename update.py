import sys
from datetime import datetime, timezone

from audit import activity, members, store


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def run(job, work):
    with store.open() as cursor:
        cursor.execute("INSERT INTO runs (job, started_at) VALUES (%s, %s)", (job, now()))
        number = cursor.lastrowid
    note, ok = "", False
    try:
        note = work()
        ok = True
    except Exception as error:
        note = f"{type(error).__name__}: {error}"
        raise
    finally:
        print(f"{job}: {note}", flush=True)
        with store.open() as cursor:
            cursor.execute("UPDATE runs SET finished_at = %s, ok = %s, note = %s WHERE id = %s", (now(), ok, note, number))
            cursor.execute("DELETE FROM runs WHERE started_at < UTC_TIMESTAMP() - INTERVAL 90 DAY")


def update_members():
    note, check = members.update()
    # these shouldn't wait for the daily run. on the first run it's everyone
    if check:
        note += ". checked: " + activity.update(check)
    return note


def update_activity():
    members.update_dates()
    return activity.update()


jobs = {"members": update_members, "activity": update_activity}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        sys.exit(f"use: python update.py {'|'.join(jobs)}")
    store.make_tables()
    run(sys.argv[1], jobs[sys.argv[1]])
