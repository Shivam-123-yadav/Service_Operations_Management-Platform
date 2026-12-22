from datetime import date, timedelta

from sqlalchemy import select

from database import Base, SessionLocal, engine
from models import JobSheet


def main():
    Base.metadata.create_all(bind=engine)
    today = date.today()
    samples = [
        ("20320018110", "Andheri", "Pending", today, today + timedelta(days=2)),
        (
            "20320018111",
            "Thane",
            "Approved Pending",
            today - timedelta(days=1),
            today + timedelta(days=1),
        ),
        ("20320018112", "Dadar", "Approved", today - timedelta(days=2), today),
        ("20320018113", "Vashi", "Closed", today - timedelta(days=5), today - timedelta(days=1)),
        ("20320018114", "Andheri", "Rejected", today - timedelta(days=3), today + timedelta(days=1)),
        ("20320018116", "Vashi", "Ready", today - timedelta(days=2), today + timedelta(days=2)),
        ("20320018115", "Thane", "Pending", today, today + timedelta(days=1)),
    ]

    created = 0
    with SessionLocal() as db:
        for job_no, branch, job_status, created_date, eta in samples:
            exists = db.scalar(select(JobSheet.id).where(JobSheet.job_no == job_no))
            if exists is not None:
                continue
            db.add(
                JobSheet(
                    job_no=job_no,
                    branch=branch,
                    status=job_status,
                    created_date=created_date,
                    eta=eta,
                    is_repaired=False if job_status == "Closed" else None,
                )
            )
            created += 1
        db.commit()
        total = db.query(JobSheet).count()
    print(f"Seeded {created} new job sheet(s). Total in DB: {total}")


if __name__ == "__main__":
    main()
