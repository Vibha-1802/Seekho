"""The metric shape every module uses."""


def metric(value, unit, method, source, numerator=None, denominator=None, status="ok", reason=None):
    if value is None and status == "ok":
        status = "unavailable"
    out = {"value": round(value, 4) if isinstance(value, float) else value, "unit": unit, "method": method,
           "source": source, "status": status}
    if numerator is not None:
        out["numerator"] = numerator
    if denominator is not None:
        out["denominator"] = denominator
    if reason:
        out["reason"] = reason
    return out


def missing(unit, method, source, reason):
    return metric(None, unit, method, source, status="unavailable", reason=reason)


def ratio(top, bottom, unit, method, source, scale=1.0):
    """Null, never zero, when there is nothing to divide by."""
    if not bottom:
        return metric(None, unit, method, source, top, bottom, "unavailable", "zero denominator")
    return metric(scale * top / bottom, unit, method, source, top, bottom)
