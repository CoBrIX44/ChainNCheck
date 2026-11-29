"""Seed a demo: users for every role, the golden DPR uploaded and processed, optional sample decisions.

    cd backend
    uv run python ../eval/golden/build.py [--scanned]      # once
    uv run python -m app.seed_demo                          # digital golden DPR
    uv run python -m app.seed_demo --scanned --decisions    # + scanned copy, + a few review decisions

Passwords come from DEMO_PASSWORD, or are generated and written to data/demo-credentials.txt
(git-ignored) — never printed. Re-running is safe: existing users/projects are reused.
"""

from __future__ import annotations

import argparse
import os
import secrets
import uuid
from pathlib import Path

from sqlalchemy import select

from app import models as M
from app.config import get_settings
from app.db import SessionLocal
from app.security import hash_password
from app.services.pipeline import process_project
from app.services.storage import save_stream

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "eval" / "golden" / "out"
USERS = [
    ("admin@example.com", "Demo Admin", "admin"),
    ("reviewer@example.com", "Demo Reviewer", "reviewer"),
    ("approver@example.com", "Demo Approver", "approver"),
    ("consultant@example.com", "Demo Consultant", "consultant"),
]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def ensure_users(password: str) -> dict[str, M.User]:
    out = {}
    with SessionLocal() as db:
        for email, name, role in USERS:
            u = db.scalar(select(M.User).where(M.User.email == email))
            if u is None:
                u = M.User(email=email, name=name, role=role, password_hash=hash_password(password))
                db.add(u)
                db.flush()
            out[role] = u
        db.commit()
    return out


def ensure_project(name: str, variant: str, users: dict[str, M.User]) -> uuid.UUID:
    src = GOLDEN / variant
    if not (src / "boq.xlsx").exists():
        raise SystemExit(
            f"missing golden variant {variant!r}: run uv run python ../eval/golden/build.py --scanned"
        )
    with SessionLocal() as db:
        p = db.scalar(select(M.Project).where(M.Project.name == name))
        if p is None:
            p = M.Project(
                name=name,
                nh_number="NH-1099",
                states=["Madhya Pradesh"],
                stage="dpr",
                contract_mode="EPC",
                created_by=users["reviewer"].id,
            )
            for role in ("reviewer", "approver", "consultant"):
                p.members.append(M.ProjectMember(user_id=users[role].id, role=role))
            db.add(p)
            db.flush()
            for f in sorted(src.iterdir()):
                if f.suffix not in (".pdf", ".xlsx"):
                    continue
                with f.open("rb") as fh:
                    path, sha, _ = save_stream(p.id, fh, f.suffix, 1 << 31)
                db.add(
                    M.Document(
                        project_id=p.id,
                        filename=f.name,
                        sha256=sha,
                        kind=f.suffix.lstrip("."),
                        mime="application/pdf" if f.suffix == ".pdf" else XLSX_MIME,
                        storage_path=str(path),
                        status="uploaded",
                    )
                )
            p.status = "uploaded"
            db.commit()
        pid, status = p.id, p.status
    if status != "reviewed":
        print(f"processing {name} ...")
        process_project(SessionLocal, pid)
    return pid


def sample_decisions(pid: uuid.UUID, reviewer: M.User) -> None:
    """A few realistic decisions so the comment matrix and readiness tiles have something to show."""
    plan = {
        "GEOM-02": ("accepted", None),
        "PAVE-01": ("accepted", None),
        "CONS-07": ("accepted", None),
        "NARR-02": ("rejected", "Duplicate of PAVE-02"),
    }
    with SessionLocal() as db:
        for f in db.scalars(select(M.Finding).where(M.Finding.project_id == pid, M.Finding.status == "open")):
            if f.rule_id in plan:
                status, reason = plan.pop(f.rule_id)
                f.status = status
                db.add(
                    M.FindingEvent(
                        finding_id=f.id,
                        user_id=reviewer.id,
                        action=status,
                        reason=reason,
                        before={"status": "open"},
                        after={"status": status},
                    )
                )
        db.commit()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scanned", action="store_true", help="also seed the scanned (OCR) copy")
    ap.add_argument("--decisions", action="store_true", help="record a few sample review decisions")
    args = ap.parse_args()

    password = os.environ.get("DEMO_PASSWORD")
    cred_file = Path(get_settings().storage_dir).parent / "demo-credentials.txt"
    if not password:
        if cred_file.exists():
            password = cred_file.read_text(encoding="utf-8").splitlines()[-1].split(": ", 1)[1]
        else:
            password = secrets.token_urlsafe(12)
            cred_file.parent.mkdir(parents=True, exist_ok=True)
            cred_file.write_text(
                "# ChainNCheck demo users (local only, do not commit)\n"
                + "".join(f"{e} ({r})\n" for e, _, r in USERS)
                + f"password: {password}\n",
                encoding="utf-8",
            )
    users = ensure_users(password)
    pid = ensure_project("Devgarh - Kanakpur 4-laning (golden test DPR)", "defected", users)
    if args.scanned:
        ensure_project("Devgarh - Kanakpur 4-laning (scanned copy)", "defected_scanned", users)
    if args.decisions:
        sample_decisions(pid, users["reviewer"])
    where = "DEMO_PASSWORD" if os.environ.get("DEMO_PASSWORD") else str(cred_file)
    print(f"demo ready: users {', '.join(e for e, _, _ in USERS)}; password in {where}")
    print(f"open http://localhost:3000/projects/{pid}")


if __name__ == "__main__":
    main()
