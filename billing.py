"""
billing.py
----------
Configurable slab-based electricity bill calculator for Indian DISCOMs,
enhanced with novel features:
  1. Month-End Predictive Bill Forecaster (Actual-to-date + LSTM forecast)
  2. Proactive Slab-Jump Early Warning & Actionable Daily Savings Advisor
  3. Rupee-Denominated Financial Accuracy Evaluation (Financial MAE, Risk of Slab Jumps)
  4. Appliance-Level Bill Breakdown (in ₹) and Anomaly Cost Quantification
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd


@dataclass
class Slab:
    upto: Optional[float]  # units; None means "and above"
    rate: float            # Rs per unit for this slab


@dataclass
class TariffPlan:
    name: str
    connection_type: str          # "Domestic (LT)" / "Commercial (LT)" etc.
    slabs: List[Slab]
    fixed_charge_per_kw: float    # Rs per kW of sanctioned load, per month
    meter_rent: float             # flat Rs per month
    electricity_duty_pct: float   # % applied on energy charges
    fppca_per_unit: float         # Rs per unit surcharge
    subsidy_threshold_units: Optional[float] = None  # units below which subsidy applies
    subsidy_per_unit: float = 0.0
    gst_pct: float = 0.0          # some commercial/industrial bills add GST


# ---------------------------------------------------------------------------
# Sample presets based on typical Indian state DISCOM tariff structures.
# ---------------------------------------------------------------------------
DISCOM_PRESETS: Dict[str, TariffPlan] = {
    "Maharashtra (MSEDCL-style, Domestic)": TariffPlan(
        name="Maharashtra Domestic",
        connection_type="Domestic (LT)",
        slabs=[
            Slab(upto=100, rate=3.44),
            Slab(upto=300, rate=7.57),
            Slab(upto=500, rate=10.34),
            Slab(upto=None, rate=11.76),
        ],
        fixed_charge_per_kw=110.0,
        meter_rent=0.0,
        electricity_duty_pct=16.0,
        fppca_per_unit=0.0,
    ),
    "Delhi (BRPL/BYPL-style, Domestic)": TariffPlan(
        name="Delhi Domestic",
        connection_type="Domestic (LT)",
        slabs=[
            Slab(upto=200, rate=3.0),
            Slab(upto=400, rate=4.5),
            Slab(upto=800, rate=6.5),
            Slab(upto=1200, rate=7.0),
            Slab(upto=None, rate=8.0),
        ],
        fixed_charge_per_kw=20.0,
        meter_rent=20.0,
        electricity_duty_pct=5.0,
        fppca_per_unit=0.2,
        subsidy_threshold_units=200,
        subsidy_per_unit=3.0,  # 100% subsidy below 200 units in Delhi
    ),
    "Karnataka (BESCOM-style, Domestic)": TariffPlan(
        name="Karnataka Domestic",
        connection_type="Domestic (LT)",
        slabs=[
            Slab(upto=100, rate=4.15),
            Slab(upto=200, rate=5.60),
            Slab(upto=300, rate=7.15),
            Slab(upto=None, rate=8.20),
        ],
        fixed_charge_per_kw=60.0,
        meter_rent=15.0,
        electricity_duty_pct=9.0,
        fppca_per_unit=0.3,
    ),
    "Uttar Pradesh (UPPCL-style, Domestic)": TariffPlan(
        name="UP Domestic",
        connection_type="Domestic (LT)",
        slabs=[
            Slab(upto=150, rate=5.5),
            Slab(upto=300, rate=6.0),
            Slab(upto=500, rate=6.5),
            Slab(upto=None, rate=7.0),
        ],
        fixed_charge_per_kw=110.0,
        meter_rent=0.0,
        electricity_duty_pct=5.0,
        fppca_per_unit=0.0,
    ),
}


@dataclass
class BillBreakdown:
    units: float
    slab_breakdown: List[Dict]
    energy_charge: float
    fixed_charge: float
    meter_rent: float
    electricity_duty: float
    fppca_charge: float
    subsidy: float
    gst: float
    total: float


@dataclass
class SlabWarning:
    is_warning: bool
    current_units: float
    projected_units: float
    current_slab_str: str
    projected_slab_str: str
    is_slab_jump: bool
    threshold_crossed: Optional[float]
    excess_units: float
    days_remaining: int
    daily_saving_needed_kwh: float
    avoidable_cost_inr: float
    warning_title: str
    recommendation: str


@dataclass
class ProjectedMonthBill:
    month_name: str
    days_observed: int
    days_remaining: int
    total_days: int
    actual_units_so_far: float
    forecast_units_remaining: float
    projected_total_units: float
    linear_extrapolated_units: float
    actual_bill_so_far: BillBreakdown
    projected_final_bill: BillBreakdown
    linear_projected_bill: BillBreakdown
    slab_warning: SlabWarning


@dataclass
class FinancialEvaluationResult:
    unit_mae: float
    unit_rmse: float
    unit_r2: float
    financial_mae_inr: float
    financial_rmse_inr: float
    mean_percentage_error_inr: float
    slab_classification_accuracy: float
    max_rupee_shock: float
    boundary_crossings_count: int
    detailed_df: pd.DataFrame


def calculate_bill(units: float, plan: TariffPlan, sanctioned_load_kw: float = 2.0) -> BillBreakdown:
    """
    Calculate a slab-wise electricity bill for the given monthly
    consumption (in units / kWh) under the given tariff plan.
    """
    if units < 0:
        raise ValueError("units must be non-negative")

    remaining = units
    lower = 0.0
    slab_breakdown = []
    energy_charge = 0.0

    for slab in plan.slabs:
        if remaining <= 0:
            break
        if slab.upto is None:
            slab_units = remaining
        else:
            slab_width = slab.upto - lower
            slab_units = min(remaining, slab_width)

        if slab_units > 0:
            slab_cost = slab_units * slab.rate
            energy_charge += slab_cost
            slab_breakdown.append({
                "range": f"{lower:.0f}-{(slab.upto if slab.upto else 'above')}",
                "units": round(slab_units, 2),
                "rate": slab.rate,
                "cost": round(slab_cost, 2),
            })
            remaining -= slab_units
            lower = slab.upto if slab.upto is not None else lower

    fixed_charge = plan.fixed_charge_per_kw * sanctioned_load_kw
    electricity_duty = energy_charge * (plan.electricity_duty_pct / 100.0)
    fppca_charge = units * plan.fppca_per_unit
    meter_rent = plan.meter_rent

    subsidy = 0.0
    if plan.subsidy_threshold_units is not None and units <= plan.subsidy_threshold_units:
        subsidy = units * plan.subsidy_per_unit
        # For Delhi-style 100% subsidy below threshold
        if plan.name == "Delhi Domestic" and units <= plan.subsidy_threshold_units:
            subsidy = energy_charge + fixed_charge + electricity_duty + fppca_charge + meter_rent

    subtotal = max(0.0, energy_charge + fixed_charge + electricity_duty + fppca_charge + meter_rent - subsidy)
    gst = subtotal * (plan.gst_pct / 100.0)
    total = subtotal + gst

    return BillBreakdown(
        units=round(units, 2),
        slab_breakdown=slab_breakdown,
        energy_charge=round(energy_charge, 2),
        fixed_charge=round(fixed_charge, 2),
        meter_rent=round(meter_rent, 2),
        electricity_duty=round(electricity_duty, 2),
        fppca_charge=round(fppca_charge, 2),
        subsidy=round(subsidy, 2),
        gst=round(gst, 2),
        total=round(total, 2),
    )


def get_active_slab_details(units: float, plan: TariffPlan) -> Tuple[int, str, float, Optional[float]]:
    """
    Returns (slab_index, slab_range_str, marginal_rate, next_threshold)
    """
    lower = 0.0
    for idx, slab in enumerate(plan.slabs):
        if slab.upto is None or units <= slab.upto:
            range_str = f"{lower:.0f}-{slab.upto if slab.upto else 'above'}"
            return idx, range_str, slab.rate, slab.upto
        lower = slab.upto
    return len(plan.slabs) - 1, f"{lower:.0f}-above", plan.slabs[-1].rate, None


def check_slab_jump_warning(
    current_units: float,
    projected_units: float,
    plan: TariffPlan,
    days_remaining: int = 10,
    sanctioned_load_kw: float = 2.0,
) -> SlabWarning:
    """
    Novelty 2: Evaluates whether consumption trajectory will breach into a higher,
    more expensive slab before the billing cycle completes. Calculates exact daily
    reduction target and financial savings achievable.
    """
    curr_idx, curr_str, curr_rate, _ = get_active_slab_details(current_units, plan)
    proj_idx, proj_str, proj_rate, proj_next_threshold = get_active_slab_details(projected_units, plan)

    # Check if a slab boundary has been or will be breached
    threshold_crossed = None
    excess_units = 0.0
    is_slab_jump = proj_idx > curr_idx

    lower = 0.0
    for slab in plan.slabs:
        if slab.upto is not None:
            if current_units <= slab.upto and projected_units > slab.upto:
                threshold_crossed = slab.upto
                excess_units = projected_units - slab.upto
                break
        lower = slab.upto if slab.upto is not None else lower

    # Even if current is already in higher slab, check if nearing next one
    if threshold_crossed is None and proj_next_threshold is not None:
        margin_to_next = proj_next_threshold - projected_units
        if margin_to_next < 25.0:  # Within 25 units of another slab jump
            threshold_crossed = proj_next_threshold
            excess_units = projected_units - (proj_next_threshold - 25.0)

    days_rem = max(1, days_remaining)
    daily_saving_needed = round(excess_units / days_rem, 2) if excess_units > 0 else 0.0

    # Calculate financial penalty of crossing this threshold
    if threshold_crossed is not None and excess_units > 0:
        bill_current_trajectory = calculate_bill(projected_units, plan, sanctioned_load_kw).total
        bill_if_capped_at_threshold = calculate_bill(threshold_crossed, plan, sanctioned_load_kw).total
        avoidable_cost = max(0.0, round(bill_current_trajectory - bill_if_capped_at_threshold, 2))
    else:
        avoidable_cost = 0.0

    is_warning = (is_slab_jump or (threshold_crossed is not None and excess_units > 0))

    if is_warning:
        warning_title = f"⚠️ Alert: On Track to Cross into Slab '{proj_str}' ({proj_rate:.2f} ₹/unit)!"
        recommendation = (
            f"You are projected to cross the {threshold_crossed:.0f} unit threshold by {excess_units:.1f} kWh. "
            f"Reduce consumption by just {daily_saving_needed:.1f} kWh/day over the next {days_rem} days "
            f"to stay in the lower tariff tier and save approx ₹{avoidable_cost:,.2f} on this bill!"
        )
    else:
        warning_title = f"✅ Healthy Trajectory: Safe inside Slab '{proj_str}'"
        recommendation = (
            f"Your projected consumption ({projected_units:.1f} units) comfortably stays within "
            f"the {proj_str} bracket. No immediate risk of expensive slab jumps."
        )

    return SlabWarning(
        is_warning=is_warning,
        current_units=round(current_units, 2),
        projected_units=round(projected_units, 2),
        current_slab_str=curr_str,
        projected_slab_str=proj_str,
        is_slab_jump=is_slab_jump,
        threshold_crossed=threshold_crossed,
        excess_units=round(excess_units, 2),
        days_remaining=days_rem,
        daily_saving_needed_kwh=daily_saving_needed,
        avoidable_cost_inr=avoidable_cost,
        warning_title=warning_title,
        recommendation=recommendation,
    )


def project_month_end_bill(
    actual_units_so_far: float,
    forecast_units_remaining: float,
    days_observed: int,
    total_days: int,
    plan: TariffPlan,
    month_name: str = "Current Month",
    sanctioned_load_kw: float = 2.0,
) -> ProjectedMonthBill:
    """
    Novelty 1: Projects the full month-end bill before the month ends
    by fusing actual observed consumption with LSTM-forecasted future units.
    """
    days_remaining = max(1, total_days - days_observed)
    projected_total = actual_units_so_far + forecast_units_remaining

    # Naive linear extrapolation benchmark (how regular DISCOM meters do it)
    linear_projected = (actual_units_so_far / max(1, days_observed)) * total_days

    actual_bill_so_far = calculate_bill(actual_units_so_far, plan, sanctioned_load_kw)
    projected_final_bill = calculate_bill(projected_total, plan, sanctioned_load_kw)
    linear_projected_bill = calculate_bill(linear_projected, plan, sanctioned_load_kw)

    slab_warn = check_slab_jump_warning(
        current_units=actual_units_so_far,
        projected_units=projected_total,
        plan=plan,
        days_remaining=days_remaining,
        sanctioned_load_kw=sanctioned_load_kw,
    )

    return ProjectedMonthBill(
        month_name=month_name,
        days_observed=days_observed,
        days_remaining=days_remaining,
        total_days=total_days,
        actual_units_so_far=round(actual_units_so_far, 2),
        forecast_units_remaining=round(forecast_units_remaining, 2),
        projected_total_units=round(projected_total, 2),
        linear_extrapolated_units=round(linear_projected, 2),
        actual_bill_so_far=actual_bill_so_far,
        projected_final_bill=projected_final_bill,
        linear_projected_bill=linear_projected_bill,
        slab_warning=slab_warn,
    )


def calculate_appliance_bill_split(
    total_bill_inr: float,
    appliance_kwh_dict: Dict[str, float],
) -> Dict[str, Dict[str, float]]:
    """
    Novelty 4a: Converts the projected bill into appliance-level Rupees (₹).
    Returns for each appliance: kwh, percentage_share, and inr_cost.
    """
    total_kwh = sum(appliance_kwh_dict.values())
    if total_kwh <= 0:
        return {}

    result = {}
    for app, kwh in appliance_kwh_dict.items():
        share = kwh / total_kwh
        cost = total_bill_inr * share
        result[app] = {
            "kwh": round(kwh, 2),
            "share_pct": round(share * 100, 1),
            "cost_inr": round(cost, 2),
        }
    return result


def evaluate_financial_metrics(
    actual_series: pd.Series,
    predicted_series: pd.Series,
    plan: TariffPlan,
    window_hours: int = 720,  # 30-day billing windows
    sanctioned_load_kw: float = 2.0,
) -> FinancialEvaluationResult:
    """
    Novelty 3: Evaluates the AI model's accuracy directly in Indian Rupees (₹)
    rather than just physical units (kW/kWh).
    Reveals non-linear financial penalties when predictions cross tariff slab boundaries.
    """
    # Align indices
    aligned = pd.DataFrame({"Actual": actual_series, "Predicted": predicted_series}).dropna()
    if len(aligned) == 0:
        raise ValueError("No overlapping points between actual and predicted.")

    # Standard Unit Metrics (in kW)
    u_mae = float(np.mean(np.abs(aligned["Actual"] - aligned["Predicted"])))
    u_rmse = float(np.sqrt(np.mean((aligned["Actual"] - aligned["Predicted"]) ** 2)))
    u_r2 = float(
        1.0 - (np.sum((aligned["Actual"] - aligned["Predicted"]) ** 2) /
               np.maximum(1e-6, np.sum((aligned["Actual"] - np.mean(aligned["Actual"])) ** 2)))
    )

    # Segment test series into billing cycles (e.g. 720 hours = 30 days)
    n_windows = max(1, len(aligned) // window_hours)
    records = []

    for i in range(n_windows):
        chunk = aligned.iloc[i * window_hours : (i + 1) * window_hours]
        if len(chunk) < window_hours // 2:
            continue
        scale_to_month = 720.0 / float(window_hours) if window_hours < 720 else 1.0
        act_units = float(chunk["Actual"].sum()) * scale_to_month
        pred_units = float(chunk["Predicted"].sum()) * scale_to_month

        act_bill = calculate_bill(act_units, plan, sanctioned_load_kw).total
        pred_bill = calculate_bill(pred_units, plan, sanctioned_load_kw).total

        act_slab_idx, act_slab_str, _, _ = get_active_slab_details(act_units, plan)
        pred_slab_idx, pred_slab_str, _, _ = get_active_slab_details(pred_units, plan)

        slab_match = (act_slab_idx == pred_slab_idx)
        rupee_diff = pred_bill - act_bill
        abs_rupee_err = abs(rupee_diff)
        pct_err = (abs_rupee_err / max(1.0, act_bill)) * 100.0

        records.append({
            "Window": f"Cycle {i + 1}",
            "Actual_kWh": round(act_units, 1),
            "Predicted_kWh": round(pred_units, 1),
            "kWh_Error": round(pred_units - act_units, 1),
            "Actual_Bill_INR": round(act_bill, 2),
            "Predicted_Bill_INR": round(pred_bill, 2),
            "Rupee_Error_INR": round(abs_rupee_err, 2),
            "Rupee_Signed_Diff_INR": round(rupee_diff, 2),
            "Percentage_Error_Pct": round(pct_err, 1),
            "Actual_Slab": act_slab_str,
            "Predicted_Slab": pred_slab_str,
            "Slab_Correctly_Identified": slab_match,
        })

    eval_df = pd.DataFrame(records)
    if eval_df.empty:
        # Fallback to single overall aggregate if test set is shorter than window_hours
        act_units = float(aligned["Actual"].sum())
        pred_units = float(aligned["Predicted"].sum())
        act_bill = calculate_bill(act_units, plan, sanctioned_load_kw).total
        pred_bill = calculate_bill(pred_units, plan, sanctioned_load_kw).total
        act_slab_idx, act_slab_str, _, _ = get_active_slab_details(act_units, plan)
        pred_slab_idx, pred_slab_str, _, _ = get_active_slab_details(pred_units, plan)
        eval_df = pd.DataFrame([{
            "Window": "Test Window",
            "Actual_kWh": round(act_units, 1),
            "Predicted_kWh": round(pred_units, 1),
            "kWh_Error": round(pred_units - act_units, 1),
            "Actual_Bill_INR": round(act_bill, 2),
            "Predicted_Bill_INR": round(pred_bill, 2),
            "Rupee_Error_INR": round(abs(pred_bill - act_bill), 2),
            "Rupee_Signed_Diff_INR": round(pred_bill - act_bill, 2),
            "Percentage_Error_Pct": round(abs(pred_bill - act_bill) / max(1.0, act_bill) * 100, 1),
            "Actual_Slab": act_slab_str,
            "Predicted_Slab": pred_slab_str,
            "Slab_Correctly_Identified": (act_slab_idx == pred_slab_idx),
        }])

    fin_mae = float(eval_df["Rupee_Error_INR"].mean())
    fin_rmse = float(np.sqrt(np.mean(eval_df["Rupee_Signed_Diff_INR"] ** 2)))
    mean_pct_err = float(eval_df["Percentage_Error_Pct"].mean())
    slab_acc = float(eval_df["Slab_Correctly_Identified"].mean())
    max_shock = float(eval_df["Rupee_Error_INR"].max())
    boundary_crossings = int((~eval_df["Slab_Correctly_Identified"]).sum())

    return FinancialEvaluationResult(
        unit_mae=round(u_mae, 4),
        unit_rmse=round(u_rmse, 4),
        unit_r2=round(u_r2, 4),
        financial_mae_inr=round(fin_mae, 2),
        financial_rmse_inr=round(fin_rmse, 2),
        mean_percentage_error_inr=round(mean_pct_err, 2),
        slab_classification_accuracy=round(slab_acc, 3),
        max_rupee_shock=round(max_shock, 2),
        boundary_crossings_count=boundary_crossings,
        detailed_df=eval_df,
    )


def custom_plan_from_ui(
    slab_rows: List[Dict],
    fixed_charge_per_kw: float,
    meter_rent: float,
    electricity_duty_pct: float,
    fppca_per_unit: float,
    subsidy_threshold_units: Optional[float] = None,
    subsidy_per_unit: float = 0.0,
    gst_pct: float = 0.0,
) -> TariffPlan:
    """Build a TariffPlan from a list of {"upto": float|None, "rate": float} dicts."""
    slabs = [Slab(upto=row["upto"], rate=row["rate"]) for row in slab_rows]
    return TariffPlan(
        name="Custom",
        connection_type="Custom",
        slabs=slabs,
        fixed_charge_per_kw=fixed_charge_per_kw,
        meter_rent=meter_rent,
        electricity_duty_pct=electricity_duty_pct,
        fppca_per_unit=fppca_per_unit,
        subsidy_threshold_units=subsidy_threshold_units,
        subsidy_per_unit=subsidy_per_unit,
        gst_pct=gst_pct,
    )
