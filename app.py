"""
TariffAware-Net: Smart Meter Forecasting & Slab-Shock Prevention
================================================================
A Decision-Focused Deep Learning Framework for Indian Smart Grids.
"""

import os
import joblib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import torch
import torch.nn as nn
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from billing import (
    DISCOM_PRESETS,
    custom_plan_from_ui,
    evaluate_financial_metrics,
)

# ----------------------------------------------------------------------
# Paths & Configuration
# ----------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
DATA_DIR = os.path.join(BASE_DIR, "data")

BASELINE_MODEL_PATH = os.path.join(MODELS_DIR, "baseline_mse_model.pth")
TARIFF_MODEL_PATH = os.path.join(MODELS_DIR, "tariff_aware_model.pth")
SCALER_PATH = os.path.join(MODELS_DIR, "scaler.pkl")
DEFAULT_DATA_PATH = os.path.join(DATA_DIR, "real_indian_smart_meter_hourly.csv")
BENCHMARK_METRICS_PATH = os.path.join(OUTPUTS_DIR, "benchmark_metrics.csv")
PREDICTIONS_COMP_PATH = os.path.join(OUTPUTS_DIR, "predictions_comparison.csv")

SEQ_LENGTH = 72
TARGET_COL = "Global_active_power"
FEATURE_COLS = [
    "Voltage", "Global_intensity", "Global_reactive_power",
    "Hour", "Day", "Month", "Year", "Weekday", "Is_Weekend"
]

st.set_page_config(
    page_title="TariffAware-Net | Smart Meter Forecasting",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------------------
# Modern Styling
# ----------------------------------------------------------------------
st.markdown("""
<style>
    .main > div { padding-top: 1rem; }
    
    .hero-container {
        background: linear-gradient(135deg, #090d16 0%, #0f172a 50%, #064e3b 100%);
        border: 1px solid #1e293b;
        border-radius: 14px;
        padding: 20px 24px;
        margin-bottom: 20px;
    }
    .hero-title {
        color: #f8fafc;
        font-size: 1.85rem;
        font-weight: 800;
        margin: 0;
        letter-spacing: -0.5px;
    }
    .hero-subtitle {
        color: #94a3b8;
        font-size: 0.98rem;
        margin-top: 5px;
        margin-bottom: 10px;
    }
    .badge-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 9999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 6px;
    }
    .badge-novelty { background: rgba(34, 197, 94, 0.18); color: #4ade80; border: 1px solid rgba(34, 197, 94, 0.4); }
    .badge-dfl { background: rgba(56, 189, 248, 0.18); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.4); }
    .badge-data { background: rgba(251, 146, 60, 0.18); color: #fb923c; border: 1px solid rgba(251, 146, 60, 0.4); }

    div[data-testid="stMetric"] {
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 10px;
        padding: 12px 16px;
    }
    div[data-testid="stMetricLabel"] {
        color: #94a3b8 !important;
        font-size: 0.82rem !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        color: #f8fafc !important;
        font-size: 1.55rem !important;
        font-weight: 700 !important;
    }
</style>
""", unsafe_allow_html=True)


# ----------------------------------------------------------------------
# Model Architecture & Inference
# ----------------------------------------------------------------------
class LSTMForecaster(nn.Module):
    def __init__(self, input_size, hidden_size=64, num_layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size, hidden_size=hidden_size,
            num_layers=num_layers, batch_first=True, dropout=dropout
        )
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, 64), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(64, 32), nn.ReLU(),
            nn.Linear(32, 1),
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.fc(out[:, -1, :]).squeeze(-1)


@st.cache_resource(show_spinner="Loading models...")
def load_models_and_scaler():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if not os.path.exists(BASELINE_MODEL_PATH) or not os.path.exists(TARIFF_MODEL_PATH) or not os.path.exists(SCALER_PATH):
        return None, None, None, device

    scaler = joblib.load(SCALER_PATH)

    b_model = LSTMForecaster(input_size=len(FEATURE_COLS)).to(device)
    b_model.load_state_dict(torch.load(BASELINE_MODEL_PATH, map_location=device))
    b_model.eval()

    t_model = LSTMForecaster(input_size=len(FEATURE_COLS)).to(device)
    t_model.load_state_dict(torch.load(TARIFF_MODEL_PATH, map_location=device))
    t_model.eval()

    return b_model, t_model, scaler, device


def process_uploaded_smart_meter(uploaded_file) -> pd.DataFrame:
    """Parses an uploaded smart meter CSV and derives the 9 required features."""
    df = pd.read_csv(uploaded_file)

    dt_col = None
    for col in df.columns:
        if col.lower() in ["datetime", "date_time", "timestamp", "time", "date"]:
            dt_col = col
            break

    if dt_col:
        df["Datetime"] = pd.to_datetime(df[dt_col], errors="coerce")
    elif "Date" in df.columns and "Time" in df.columns:
        df["Datetime"] = pd.to_datetime(df["Date"].astype(str) + " " + df["Time"].astype(str), errors="coerce")
    else:
        df["Datetime"] = pd.date_range("2021-01-01", periods=len(df), freq="1h")

    df = df.dropna(subset=["Datetime"]).sort_values("Datetime").reset_index(drop=True)
    df = df.set_index("Datetime")

    target_col = None
    for pt in ["global_active_power", "active_power", "kwh", "units", "power_kw", "consumption", "units_consumed", "load_kw"]:
        for col in df.columns:
            if pt in col.lower():
                target_col = col
                break
        if target_col:
            break

    if not target_col:
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        if len(numeric_cols) > 0:
            target_col = numeric_cols[0]
        else:
            raise ValueError("No numeric power/consumption column found in uploaded CSV.")

    df["Global_active_power"] = pd.to_numeric(df[target_col], errors="coerce").fillna(0.0)

    if "Voltage" not in df.columns:
        df["Voltage"] = 230.0
    else:
        df["Voltage"] = pd.to_numeric(df["Voltage"], errors="coerce").fillna(230.0)

    if "Global_reactive_power" not in df.columns:
        df["Global_reactive_power"] = df["Global_active_power"] * 0.15
    else:
        df["Global_reactive_power"] = pd.to_numeric(df["Global_reactive_power"], errors="coerce").fillna(0.0)

    if "Global_intensity" not in df.columns:
        df["Global_intensity"] = (df["Global_active_power"] * 1000.0) / (df["Voltage"] + 1e-5)
    else:
        df["Global_intensity"] = pd.to_numeric(df["Global_intensity"], errors="coerce").fillna(1.0)

    df["Hour"] = df.index.hour
    df["Day"] = df.index.day
    df["Month"] = df.index.month
    df["Year"] = df.index.year
    df["Weekday"] = df.index.dayofweek
    df["Is_Weekend"] = df["Weekday"].isin([5, 6]).astype(float)

    return df


def run_dual_inference(df: pd.DataFrame, b_model, t_model, scaler, device, seq_len: int = 72) -> pd.DataFrame:
    """Runs batch inference for both models on a dataset."""
    features = scaler.transform(df[FEATURE_COLS])
    actuals = df[TARGET_COL].values
    times = df.index

    X, y, dts = [], [], []
    for i in range(len(df) - seq_len):
        X.append(features[i : i + seq_len])
        y.append(actuals[i + seq_len])
        dts.append(times[i + seq_len])

    if len(X) == 0:
        raise ValueError(f"Dataset has {len(df)} records, which is less than sequence length {seq_len}.")

    X_tensor = torch.tensor(np.array(X, dtype=np.float32)).to(device)

    with torch.no_grad():
        b_preds = np.maximum(0.0, b_model(X_tensor).cpu().numpy())
        t_preds = np.maximum(0.0, t_model(X_tensor).cpu().numpy())

    return pd.DataFrame({
        "Datetime": dts,
        "Actual": y,
        "Baseline_Pred": b_preds,
        "TariffAware_Pred": t_preds,
    })


@st.cache_data(show_spinner=False)
def get_dataset_predictions(csv_path: str, _b_model, _t_model, _scaler, _device) -> pd.DataFrame:
    df_raw = process_uploaded_smart_meter(csv_path)
    return run_dual_inference(df_raw, _b_model, _t_model, _scaler, _device, SEQ_LENGTH)


INDIAN_METER_PRESETS = {
    "Meter BR02 - Bareilly, UP (UPPCL Urban Domestic)": {
        "file": "real_indian_smart_meter_hourly.csv",
        "region": "Bareilly, Uttar Pradesh",
        "discom": "Uttar Pradesh (UPPCL-style, Domestic)",
        "load_desc": "Medium Domestic Urban · 4,200 Observations · Base 0.4–1.8 kW",
        "default_load": 2.0,
    },
    "Meter MT05 - Mathura, UP (UPPCL Semi-Urban / Festival Surges)": {
        "file": "real_indian_smart_meter_mathura_MT05.csv",
        "region": "Mathura, Uttar Pradesh",
        "discom": "Uttar Pradesh (UPPCL-style, Domestic)",
        "load_desc": "Semi-Urban Domestic · 4,200 Observations · High Diwali/Surge Loads",
        "default_load": 2.5,
    },
    "Meter MH01 - Mumbai/Pune, MH (MSEDCL Coastal AC Cooling)": {
        "file": "real_indian_smart_meter_mumbai_MH01.csv",
        "region": "Mumbai / Thane, Maharashtra",
        "discom": "Maharashtra (MSEDCL-style, Domestic)",
        "load_desc": "Coastal Metro Domestic · 4,200 Observations · High Humidity AC Load",
        "default_load": 3.0,
    },
    "Meter KA03 - Bengaluru, KA (BESCOM Tech Corridor Apartment)": {
        "file": "real_indian_smart_meter_bengaluru_KA03.csv",
        "region": "Bengaluru, Karnataka",
        "discom": "Karnataka (BESCOM-style, Domestic)",
        "load_desc": "Tech Corridor Apartment · 4,200 Observations · EV & Tech Appliances",
        "default_load": 2.5,
    },
    "Meter DL04 - Delhi NCR (BRPL Climatological Extreme Peaks)": {
        "file": "real_indian_smart_meter_delhi_DL04.csv",
        "region": "Delhi NCR",
        "discom": "Delhi (BRPL/BYPL-style, Domestic)",
        "load_desc": "North India Metro · 4,200 Observations · 45°C Summer Heatwave Peaks",
        "default_load": 4.0,
    },
    "Annual Smart Meter (Full 365 Days / 8,760 Hours Continuous)": {
        "file": "real_indian_smart_meter_annual_8760h.csv",
        "region": "Pan-India AMI Smart Grid",
        "discom": "Maharashtra (MSEDCL-style, Domestic)",
        "load_desc": "Full Annual Cycle · 8,760 Observations · All Indian Seasons (Summer/Monsoon/Winter)",
        "default_load": 3.0,
    },
}


def compute_metrics_table(comp_df: pd.DataFrame, plan, sanctioned_load: float = 2.0) -> pd.DataFrame:
    """Computes physical and financial evaluation metrics for both models."""
    b_rmse = float(np.sqrt(mean_squared_error(comp_df["Actual"], comp_df["Baseline_Pred"])))
    b_mae = float(mean_absolute_error(comp_df["Actual"], comp_df["Baseline_Pred"]))
    b_r2 = float(r2_score(comp_df["Actual"], comp_df["Baseline_Pred"]))

    t_rmse = float(np.sqrt(mean_squared_error(comp_df["Actual"], comp_df["TariffAware_Pred"])))
    t_mae = float(mean_absolute_error(comp_df["Actual"], comp_df["TariffAware_Pred"]))
    t_r2 = float(r2_score(comp_df["Actual"], comp_df["TariffAware_Pred"]))

    fin_b = evaluate_financial_metrics(comp_df["Actual"], comp_df["Baseline_Pred"], plan, 168, sanctioned_load)
    fin_t = evaluate_financial_metrics(comp_df["Actual"], comp_df["TariffAware_Pred"], plan, 168, sanctioned_load)

    return pd.DataFrame([
        {
            "Model": "Baseline LSTM (MSE Loss)",
            "Physical_RMSE_kW": round(b_rmse, 4),
            "Physical_MAE_kW": round(b_mae, 4),
            "R2_Score": round(b_r2, 4),
            "Financial_MAE_INR": round(fin_b.financial_mae_inr, 2),
            "Financial_RMSE_INR": round(fin_b.financial_rmse_inr, 2),
            "Slab_Classification_Accuracy_Pct": round(fin_b.slab_classification_accuracy * 100, 1),
            "Max_Slab_Shock_INR": round(fin_b.max_rupee_shock, 2),
        },
        {
            "Model": "Proposed TariffAware-Net (Smart AI)",
            "Physical_RMSE_kW": round(t_rmse, 4),
            "Physical_MAE_kW": round(t_mae, 4),
            "R2_Score": round(t_r2, 4),
            "Financial_MAE_INR": round(fin_t.financial_mae_inr, 2),
            "Financial_RMSE_INR": round(fin_t.financial_rmse_inr, 2),
            "Slab_Classification_Accuracy_Pct": round(fin_t.slab_classification_accuracy * 100, 1),
            "Max_Slab_Shock_INR": round(fin_t.max_rupee_shock, 2),
        }
    ])


# ----------------------------------------------------------------------
# Application Header
# ----------------------------------------------------------------------
st.markdown("""
<div class="hero-container">
  <div class="hero-title">⚡ TariffAware-Net: Smart Meter Forecasting & Slab-Shock Prevention</div>
  <div class="hero-subtitle">
    Dual-Model Benchmark · Baseline LSTM (Standard MSE) vs. Proposed TariffAware-Net (Smart AI)
  </div>
  <div>
    <span class="badge-pill badge-novelty">🏆 TariffAware-Net</span>
    <span class="badge-pill badge-dfl">🎯 Decision-Focused Learning</span>
    <span class="badge-pill badge-data">📍 Real AMI Smart Meter Data</span>
  </div>
</div>
""", unsafe_allow_html=True)


# ----------------------------------------------------------------------
# Sidebar: Dataset Selection & Tariff Configuration
# ----------------------------------------------------------------------
st.sidebar.header("⚙️ Configuration")

# 1. Dataset Selection & Upload
st.sidebar.subheader("📁 Dataset Selection")
data_source_mode = st.sidebar.radio(
    "Data Source Mode",
    ["Preloaded Indian Smart Meter", "Upload Custom Smart Meter CSV"],
    index=0
)

b_model, t_model, scaler, device = load_models_and_scaler()

preds_comp_df = None
metrics_df = None
rec_discom = "Maharashtra (MSEDCL-style, Domestic)"
rec_load = 2.0

if data_source_mode == "Preloaded Indian Smart Meter":
    selected_meter_key = st.sidebar.selectbox(
        "Select Indian Smart Meter Profile",
        list(INDIAN_METER_PRESETS.keys()),
        index=0
    )
    meter_meta = INDIAN_METER_PRESETS[selected_meter_key]
    csv_path = os.path.join(DATA_DIR, meter_meta["file"])
    rec_discom = meter_meta["discom"]
    rec_load = meter_meta["default_load"]

    st.sidebar.info(f"📍 **{meter_meta['region']}**\n\n⚡ {meter_meta['load_desc']}")

    if meter_meta["file"] == "real_indian_smart_meter_hourly.csv" and os.path.exists(PREDICTIONS_COMP_PATH):
        preds_comp_df = pd.read_csv(PREDICTIONS_COMP_PATH, parse_dates=["Datetime"])
    else:
        with st.spinner(f"Running dual-model forecasting for {meter_meta['region']}..."):
            preds_comp_df = get_dataset_predictions(csv_path, b_model, t_model, scaler, device)
else:
    uploaded_file = st.sidebar.file_uploader("Upload CSV file", type=["csv"])
    if uploaded_file is not None:
        try:
            uploaded_df = process_uploaded_smart_meter(uploaded_file)
            st.sidebar.success(f"Loaded {len(uploaded_df):,} records ({uploaded_df.index.min().strftime('%Y-%m-%d')} to {uploaded_df.index.max().strftime('%Y-%m-%d')})")
            
            with st.spinner("Running dual-model inference on uploaded data..."):
                preds_comp_df = run_dual_inference(uploaded_df, b_model, t_model, scaler, device, SEQ_LENGTH)
        except Exception as e:
            st.sidebar.error(f"Error parsing file: {e}")
            st.stop()
    else:
        st.sidebar.info("Upload a smart meter `.csv` file to run dual-model forecasting.")
        st.stop()

# 2. Indian DISCOM Tariff
st.sidebar.subheader("🏛️ Indian DISCOM Tariff")
discom_presets = [
    "Maharashtra (MSEDCL-style, Domestic)",
    "Uttar Pradesh (UPPCL-style, Domestic)",
    "Delhi (BRPL/BYPL-style, Domestic)",
    "Karnataka (BESCOM-style, Domestic)",
    "Custom DISCOM",
]
def_discom_idx = discom_presets.index(rec_discom) if rec_discom in discom_presets else 0
selected_discom = st.sidebar.selectbox("State DISCOM Preset", discom_presets, index=def_discom_idx)
sanctioned_load = st.sidebar.slider("Sanctioned Load (kW)", 1.0, 10.0, float(rec_load), 0.5)

if selected_discom == "Custom DISCOM":
    with st.sidebar.expander("Configure Custom Tariff"):
        plan = custom_plan_from_ui()
else:
    plan = DISCOM_PRESETS[selected_discom]

# Dynamically compute metrics for the active DISCOM tariff & sanctioned load
if preds_comp_df is not None:
    metrics_df = compute_metrics_table(preds_comp_df, plan, sanctioned_load)

if preds_comp_df is None or metrics_df is None:
    st.info("Please select a valid dataset or upload a smart meter CSV.")
    st.stop()


# ----------------------------------------------------------------------
# Navigation Tabs
# ----------------------------------------------------------------------
tab_benchmark, tab_diagnostics, tab_tariff = st.tabs([
    "🏆 Model Benchmark & Forecasting",
    "💰 Financial Regret & Slab Diagnostics",
    "🏛️ DISCOM Tariff Slabs",
])


# ======================================================================
# TAB 1: MODEL BENCHMARK & FORECASTING
# ======================================================================
with tab_benchmark:
    base_row = metrics_df[metrics_df["Model"].str.contains("Baseline")].iloc[0]
    prop_row = metrics_df[metrics_df["Model"].str.contains("Proposed|Tariff")].iloc[0]

    shock_reduction = ((base_row["Max_Slab_Shock_INR"] - prop_row["Max_Slab_Shock_INR"]) / base_row["Max_Slab_Shock_INR"]) * 100.0
    var_reduction = ((base_row["Financial_RMSE_INR"] - prop_row["Financial_RMSE_INR"]) / base_row["Financial_RMSE_INR"]) * 100.0

    st.markdown("### 📊 Head-to-Head Performance Benchmark")
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)

    kpi1.metric(
        label="Physical RMSE (kW)",
        value=f"{prop_row['Physical_RMSE_kW']:.4f} kW",
        delta=f"{prop_row['Physical_RMSE_kW'] - base_row['Physical_RMSE_kW']:+.4f} vs Baseline",
        delta_color="inverse",
    )
    kpi2.metric(
        label="Financial RMSE (₹)",
        value=f"₹{prop_row['Financial_RMSE_INR']:.2f}",
        delta=f"-{var_reduction:.1f}% Variance",
        delta_color="normal",
    )
    kpi3.metric(
        label="Max Slab Shock Risk (₹)",
        value=f"₹{prop_row['Max_Slab_Shock_INR']:.2f}",
        delta=f"-{shock_reduction:.1f}% Safer",
        delta_color="normal",
    )
    kpi4.metric(
        label="Slab Identification Accuracy",
        value=f"{prop_row['Slab_Classification_Accuracy_Pct']:.1f}%",
        delta="Protected Boundary",
    )

    st.markdown("---")

    # Interactive Forecast Plot
    st.markdown("### 📈 Demand Forecast: Ground Truth vs Baseline MSE vs TariffAware-Net")
    
    col_win, col_preset = st.columns([3, 1])
    with col_preset:
        preset_view = st.selectbox(
            "Quick Zoom",
            ["Custom (Use Slider)", "Last 7 Days (168h)", "Last 14 Days (336h)", "Last 30 Days (720h)", "Full Series"],
            index=0,
        )
    with col_win:
        if preset_view == "Last 7 Days (168h)":
            slider_default = min(168, len(preds_comp_df))
        elif preset_view == "Last 14 Days (336h)":
            slider_default = min(336, len(preds_comp_df))
        elif preset_view == "Last 30 Days (720h)":
            slider_default = min(720, len(preds_comp_df))
        elif preset_view == "Full Series":
            slider_default = len(preds_comp_df)
        else:
            slider_default = min(168, len(preds_comp_df))

        window_hours = st.slider(
            "Evaluation Window (Hours)",
            min_value=24,
            max_value=len(preds_comp_df),
            value=slider_default,
            step=24,
            key=f"win_slider_{preset_view}",
        )

    sample_df = preds_comp_df.tail(window_hours)

    fig_traj = go.Figure()
    fig_traj.add_trace(go.Scatter(
        x=sample_df["Datetime"], y=sample_df["Actual"],
        mode="lines", name="Ground Truth (Actual Demand)",
        line=dict(color="#38bdf8", width=2.4),
    ))
    fig_traj.add_trace(go.Scatter(
        x=sample_df["Datetime"], y=sample_df["Baseline_Pred"],
        mode="lines", name="Baseline LSTM (Standard MSE)",
        line=dict(color="#f87171", width=1.8, dash="dash"),
    ))
    fig_traj.add_trace(go.Scatter(
        x=sample_df["Datetime"], y=sample_df["TariffAware_Pred"],
        mode="lines", name="Proposed TariffAware-Net (Smart AI)",
        line=dict(color="#4ade80", width=2.2),
    ))

    fig_traj.update_layout(
        title=f"Comparative Demand Trajectory ({window_hours} Hours)",
        xaxis_title="Timeline",
        yaxis_title="Power (kW)",
        template="plotly_dark",
        hovermode="x unified",
        height=430,
        margin=dict(l=20, r=20, t=45, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig_traj, width='stretch')

    st.markdown("### 📋 Dual-Model Benchmark Comparison Table")
    st.dataframe(metrics_df, width='stretch', hide_index=True)


# ======================================================================
# TAB 2: FINANCIAL REGRET & SLAB DIAGNOSTICS
# ======================================================================
with tab_diagnostics:
    fin_base = evaluate_financial_metrics(
        actual_series=preds_comp_df["Actual"],
        predicted_series=preds_comp_df["Baseline_Pred"],
        plan=plan,
        window_hours=168,
        sanctioned_load_kw=sanctioned_load,
    )
    fin_prop = evaluate_financial_metrics(
        actual_series=preds_comp_df["Actual"],
        predicted_series=preds_comp_df["TariffAware_Pred"],
        plan=plan,
        window_hours=168,
        sanctioned_load_kw=sanctioned_load,
    )

    tbl_base = fin_base.detailed_df.copy()
    tbl_prop = fin_prop.detailed_df.copy()

    tbl_comp = pd.DataFrame({
        "Billing Cycle": tbl_base["Window"],
        "Actual Bill (₹)": tbl_base["Actual_Bill_INR"],
        "Baseline Forecast Bill (₹)": tbl_base["Predicted_Bill_INR"],
        "TariffAware Forecast Bill (₹)": tbl_prop["Predicted_Bill_INR"],
        "Baseline Rupee Error (₹)": tbl_base["Rupee_Error_INR"],
        "TariffAware Rupee Error (₹)": tbl_prop["Rupee_Error_INR"],
        "Slab Protected": tbl_prop["Slab_Correctly_Identified"].map({True: "✅ Yes", False: "❌ No"}),
    })

    st.markdown("### 📋 Cycle-by-Cycle Financial Ledger & Slab Protection")
    st.dataframe(tbl_comp, width='stretch', hide_index=True)


# ======================================================================
# TAB 3: DISCOM TARIFF SLABS & BILLING STRUCTURE
# ======================================================================
with tab_tariff:
    st.markdown(f"### 🏛️ {plan.name} Slab Tiers")

    slab_records = []
    for i, s in enumerate(plan.slabs):
        if i == 0:
            slab_range = f"0 to {s.upto} units"
        elif s.upto is not None:
            slab_range = f"{plan.slabs[i-1].upto + 1} to {s.upto} units"
        else:
            slab_range = f"Above {plan.slabs[i-1].upto} units"
        
        slab_records.append({
            "Slab Tier": f"Tier {i + 1}",
            "Consumption Range": slab_range,
            "Energy Rate": f"₹{s.rate:.2f} / unit",
            "Fixed Charge": f"₹{plan.fixed_charge_per_kw:.2f} / kW / month",
            "Electricity Duty": f"{plan.electricity_duty_pct:.1f}%",
        })

    st.dataframe(pd.DataFrame(slab_records), width='stretch', hide_index=True)


# ----------------------------------------------------------------------
# Footer
# ----------------------------------------------------------------------
st.markdown("---")
st.caption(
    "TariffAware-Net · Decision-Focused Deep Learning Framework · PyTorch LSTM · Real Smart Meter AMI Telemetry"
)
