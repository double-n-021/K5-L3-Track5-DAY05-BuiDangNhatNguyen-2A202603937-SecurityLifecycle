from datetime import datetime
from fractions import Fraction
import math


def _is_num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    """Compare observed row count against same-window baseline."""
    if (isinstance(baseline, bool) or not isinstance(baseline, int) or baseline < 0
            or isinstance(observed, bool) or not isinstance(observed, int) or observed < 0
            or not _is_num(minimum) or not (0.0 <= minimum <= 1.0)):
        raise ValueError("Tham số volume_check không hợp lệ")
    if baseline == 0:
        return {"volume_ratio": None, "action": "PASS"}
    ratio = observed / baseline
    return {
        "volume_ratio": round(ratio, 4),
        "action": "WARN" if ratio < minimum else "PASS",
    }


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    """Measure publication age in minutes against freshness threshold."""
    if not _is_num(max_minutes) or max_minutes <= 0:
        raise ValueError("Ngưỡng max_minutes phải dương và hữu hạn")
    try:
        checked = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
        latest = datetime.fromisoformat(latest_published_at.replace("Z", "+00:00"))
    except Exception as exc:
        raise ValueError("Mốc thời gian ISO-8601 không hợp lệ") from exc
    if checked.tzinfo is None or latest.tzinfo is None:
        raise ValueError("Thiếu múi giờ trên mốc thời gian")
    age_minutes = (checked - latest).total_seconds() / 60.0
    if age_minutes < 0:
        raise ValueError("Mốc công bố nằm sau thời điểm kiểm")
    return {
        "age_minutes": round(age_minutes, 4),
        "action": "WARN" if age_minutes > max_minutes else "PASS",
    }


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    """Evaluate observed metric against sample mean +/- sensitivity * sample std."""
    if direction not in ("drop", "spike", "both"):
        raise ValueError("direction phải là drop, spike hoặc both")
    if not _is_num(sensitivity) or sensitivity <= 0:
        raise ValueError("sensitivity phải dương và hữu hạn")
    if not isinstance(history, list) or len(history) < 2:
        raise ValueError("Lịch sử cần ít nhất 2 điểm")
    if not all(_is_num(x) and x >= 0 for x in history) or not _is_num(observed) or observed < 0:
        raise ValueError("Giá trị lịch sử và quan sát phải là số không âm hữu hạn")

    mean = sum(history) / len(history)
    variance = sum((x - mean) ** 2 for x in history) / (len(history) - 1)
    std = math.sqrt(variance)
    lower = mean - sensitivity * std
    upper = mean + sensitivity * std

    if std == 0:
        z_score = None
    else:
        z_score = round((observed - mean) / std, 2)

    if direction == "drop":
        warn = observed < lower
    elif direction == "spike":
        warn = observed > upper
    else:
        warn = observed < lower or observed > upper

    return {
        "expected": round(mean, 2),
        "lower": round(lower, 2),
        "upper": round(upper, 2),
        "z_score": z_score,
        "action": "WARN" if warn else "PASS",
    }


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    """Check status share shift against historical distribution band."""
    def _share(batch: dict) -> float:
        if not isinstance(batch, dict) or not batch:
            raise ValueError("Lô phân phối không hợp lệ")
        total = 0.0
        for count in batch.values():
            if not _is_num(count) or count < 0:
                raise ValueError("Số hàng theo trạng thái phải là số không âm hữu hạn")
            total += count
        if total <= 0:
            raise ValueError("Tổng số hàng trong lô phải lớn hơn 0")
        target = batch.get(value, 0)
        return target / total

    hist_shares = [_share(batch) for batch in history]
    obs_share = _share(observed)
    band = baseline_band(hist_shares, obs_share, sensitivity=sensitivity, direction="both")
    return {"share": round(obs_share, 4)} | band


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    """Compute SLI and remaining error budget using exact Fraction comparisons."""
    if (isinstance(good, bool) or not isinstance(good, int) or good < 0
            or isinstance(total, bool) or not isinstance(total, int) or total < 0
            or good > total or not _is_num(target) or not (0.0 < target < 1.0)):
        raise ValueError("Tham số slo_check không hợp lệ")
    if total == 0:
        return {"sli": None, "budget_remaining": None, "action": "PASS"}

    sli_frac = Fraction(good, total)
    target_frac = Fraction(str(target))
    bad = total - good
    allowed_bad = (1 - target_frac) * total
    budget_rem = 1 - Fraction(bad) / allowed_bad
    action = "PASS" if sli_frac >= target_frac else "WARN"
    return {
        "sli": round(float(sli_frac), 6),
        "budget_remaining": round(float(budget_rem), 6),
        "action": action,
    }
