"""The metric shape every module uses."""


def num(x):
    """Short display of a number for worked examples."""
    if isinstance(x, float):
        return f"{x:.3f}".rstrip("0").rstrip(".") or "0"
    return str(x)


def metric(value, unit, method, source, numerator=None, denominator=None, status="ok", reason=None, working=None):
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
    if working:
        out["working"] = working
    return out


def missing(unit, method, source, reason):
    return metric(None, unit, method, source, status="unavailable", reason=reason)


def ratio(top, bottom, unit, method, source, scale=1.0):
    """Null, never zero, when there is nothing to divide by."""
    if not bottom:
        return metric(None, unit, method, source, top, bottom, "unavailable", "zero denominator",
                      working=f"{num(top)} ÷ {num(bottom)}: cannot divide by zero")
    value = scale * top / bottom
    lead = f"{num(scale)} × " if scale != 1 else ""
    return {**metric(value, unit, method, source, top, bottom, working=f"{lead}{num(top)} ÷ {num(bottom)} = {num(value)}"),
            "scale": scale}
