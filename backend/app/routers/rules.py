"""Rule catalogue + admin overrides with dry run (UF-5)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import models as M
from app.db import get_db
from app.deps import current_user, require_roles
from app.schemas import DryRunIn, DryRunOut, RuleOut, RuleOverrideIn
from app.services.review import build_context
from app.services.rules import override_dict, overrides
from core.engine.loader import load_rules
from core.engine.runner import run_rules
from core.engine.types import Rule, apply_override, validate_override

router = APIRouter(tags=["rules"])


def _out(base: Rule, o: M.RuleOverride | None) -> RuleOut:
    eff = apply_override(base, override_dict(o))
    return RuleOut(
        id=base.id,
        title=base.title,
        category=base.category,
        severity=eff.severity,
        default_severity=base.severity,
        reference=base.reference,
        verify=base.verify,
        enabled=eff.enabled,
        default_enabled=base.enabled,
        check=base.check,
        message=base.message,
        comment=base.comment,
        params=eff.params,
        default_params=base.params,
        overridden=bool(override_dict(o)),
        version=eff.version,
    )


def _rule(rule_id: str) -> Rule:
    r = next((r for r in load_rules() if r.id == rule_id), None)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rule not found")
    return r


@router.get("/rules", response_model=list[RuleOut])
def list_rules(db: Session = Depends(get_db), user: M.User = Depends(current_user)) -> list[RuleOut]:
    ovs = overrides(db)
    return [_out(r, ovs.get(r.id)) for r in load_rules()]


@router.put("/rules/{rule_id}/override", response_model=RuleOut)
def set_override(
    rule_id: str,
    body: RuleOverrideIn,
    db: Session = Depends(get_db),
    user: M.User = Depends(require_roles("admin")),
) -> RuleOut:
    base = _rule(rule_id)
    proposal = body.model_dump(exclude_none=True)
    if errors := validate_override(base, proposal):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(errors))
    o = db.get(M.RuleOverride, rule_id)
    before = override_dict(o)
    if o is None:
        o = M.RuleOverride(rule_id=rule_id)
        db.add(o)
    o.enabled, o.severity, o.params, o.updated_by = body.enabled, body.severity, body.params, user.id
    db.add(
        M.AuditLog(
            user_id=user.id,
            action="rule.override",
            target=rule_id,
            payload={"before": before, "after": proposal},
        )
    )
    db.commit()
    return _out(base, o)


@router.delete("/rules/{rule_id}/override", response_model=RuleOut)
def clear_override(
    rule_id: str, db: Session = Depends(get_db), user: M.User = Depends(require_roles("admin"))
) -> RuleOut:
    base = _rule(rule_id)
    o = db.get(M.RuleOverride, rule_id)
    if o is not None:
        db.add(
            M.AuditLog(
                user_id=user.id, action="rule.reset", target=rule_id, payload={"before": override_dict(o)}
            )
        )
        db.delete(o)
        db.commit()
    return _out(base, None)


@router.post("/rules/{rule_id}/dry-run", response_model=DryRunOut)
def dry_run(
    rule_id: str,
    body: DryRunIn,
    db: Session = Depends(get_db),
    user: M.User = Depends(require_roles("admin")),
) -> dict:
    """Evaluate the rule with the proposed settings on one project; compare with the current settings.
    Nothing is saved."""
    base = _rule(rule_id)
    project = db.get(M.Project, body.project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    proposal = body.model_dump(exclude_none=True, exclude={"project_id"})
    if errors := validate_override(base, proposal):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(errors))
    current_rule = apply_override(base, override_dict(db.get(M.RuleOverride, rule_id)))
    proposed_rule = apply_override(base, {**override_dict(db.get(M.RuleOverride, rule_id)), **proposal})
    ctx, _ = build_context(db, project.id, None)

    def run(rule: Rule) -> dict[str, dict]:
        out = {}
        for f in run_rules(ctx, [rule]):
            out[f.dedupe_key.split(":", 1)[1]] = {
                "severity": f.severity,
                "message": f.message,
                "chainage_from": f.chainage_from,
            }
        return out

    cur, new = run(current_rule), run(proposed_rule)
    return {
        "rule_id": rule_id,
        "project_id": str(project.id),
        "current": list(cur.values()),
        "proposed": list(new.values()),
        "added": [new[k] for k in new.keys() - cur.keys()],
        "removed": [cur[k] for k in cur.keys() - new.keys()],
        "changed": [new[k] for k in new.keys() & cur.keys() if new[k] != cur[k]],
    }
