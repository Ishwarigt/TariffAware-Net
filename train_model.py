"""
train_model.py
--------------
Academic Benchmarking Pipeline for Research Paper Publication:

  Model 1 (Baseline):
    - 2-layer LSTM trained on Standard Physical MSE Loss (Kilowatts).
    
  Model 2 (Proposed Novelty - TariffAware-Net):
    - 2-layer LSTM trained on Differentiable Slab-Tariff Loss (DiffTariff Loss).
    - Directly penalizes financial regret and slab-boundary misclassification.

Outputs:
  - models/baseline_mse_model.pth
  - models/tariff_aware_model.pth
  - models/scaler.pkl
  - outputs/predictions_comparison.csv
  - outputs/benchmark_metrics.csv
"""

import os
import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from dataset_loader import load_smart_meter_data
from tariff_loss import TariffAwareLoss
from billing import DISCOM_PRESETS, evaluate_financial_metrics

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")

BASELINE_MODEL_PATH = os.path.join(MODELS_DIR, "baseline_mse_model.pth")
TARIFF_MODEL_PATH = os.path.join(MODELS_DIR, "tariff_aware_model.pth")
LEGACY_MODEL_PATH = os.path.join(MODELS_DIR, "best_model.pth")  # for backward compatibility
SCALER_PATH = os.path.join(MODELS_DIR, "scaler.pkl")
PREDICTIONS_PATH = os.path.join(OUTPUTS_DIR, "predictions_comparison.csv")
METRICS_PATH = os.path.join(OUTPUTS_DIR, "benchmark_metrics.csv")

SEQ_LENGTH = 72  # 3 days of hourly history (72 hours)
TARGET_COL = "Global_active_power"
FEATURE_COLS = [
    "Voltage",
    "Global_intensity",
    "Global_reactive_power",
    "Hour",
    "Day",
    "Month",
    "Year",
    "Weekday",
    "Is_Weekend",
]


class LSTMForecaster(nn.Module):
    """Deep Recurrent Architecture for Smart Meter Demand Forecasting."""
    def __init__(self, input_size, hidden_size=64, num_layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1),
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        out = out[:, -1, :]  # last time step
        return self.fc(out).squeeze(-1)


def make_sequences(features: np.ndarray, target: np.ndarray, seq_len: int):
    X, y = [], []
    for i in range(len(features) - seq_len):
        X.append(features[i : i + seq_len])
        y.append(target[i + seq_len])
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def train_single_model(
    model: nn.Module,
    loader: torch.utils.data.DataLoader,
    loss_fn,
    epochs: int,
    device: torch.device,
    name: str = "Model",
) -> nn.Module:
    print(f"\n---> Training {name} for {epochs} epochs on {device}...")
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)
    model.train()
    
    for epoch in range(epochs):
        epoch_loss = 0.0
        for xb, yb in loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad()
            pred = model(xb)
            
            # Support both standard MSELoss and custom TariffAwareLoss (returns loss, metrics)
            loss_out = loss_fn(pred, yb)
            loss = loss_out[0] if isinstance(loss_out, tuple) else loss_out
            
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            epoch_loss += loss.item() * xb.size(0)
            
        epoch_loss /= len(loader.dataset)
        print(f"[{name}] Epoch {epoch+1:02d}/{epochs:02d} - Training Loss: {epoch_loss:.5f}")
        
    return model


def main():
    os.makedirs(MODELS_DIR, exist_ok=True)
    os.makedirs(OUTPUTS_DIR, exist_ok=True)

    print("=" * 70)
    print("[URJAVISION AI: ACADEMIC BENCHMARK TRAINING PIPELINE]")
    print("=" * 70)

    # 1. Ingest Real Smart Meter Dataset
    df = load_smart_meter_data()
    all_cols = FEATURE_COLS
    data_all = df[all_cols + [TARGET_COL]].dropna()

    # 2. Chronological Train-Test Split (80% Train, 20% Held-Out Test)
    split_idx = int(len(data_all) * 0.8)
    train_df = data_all.iloc[:split_idx]
    test_df = data_all.iloc[split_idx - SEQ_LENGTH:]

    scaler = StandardScaler()
    scaler.fit(train_df[all_cols])

    train_feats = scaler.transform(train_df[all_cols])
    train_target = train_df[TARGET_COL].values
    test_feats = scaler.transform(test_df[all_cols])
    test_target = test_df[TARGET_COL].values

    X_train, y_train = make_sequences(train_feats, train_target, SEQ_LENGTH)
    X_test, y_test = make_sequences(test_feats, test_target, SEQ_LENGTH)
    test_datetimes = test_df.index[SEQ_LENGTH : SEQ_LENGTH + len(y_test)]

    print(f"Data Shapes -> Train: {X_train.shape}, Test: {X_test.shape}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_dataset = torch.utils.data.TensorDataset(
        torch.tensor(X_train), torch.tensor(y_train)
    )
    train_loader = torch.utils.data.DataLoader(train_dataset, batch_size=128, shuffle=True)
    X_test_tensor = torch.tensor(X_test, dtype=torch.float32).to(device)

    EPOCHS = 10

    # -------------------------------------------------------------
    # 3. Model 1 (Baseline): Standard LSTM trained on MSE Loss (kW)
    # -------------------------------------------------------------
    torch.manual_seed(42)
    baseline_model = LSTMForecaster(input_size=len(all_cols)).to(device)
    baseline_loss_fn = nn.MSELoss()
    baseline_model = train_single_model(
        baseline_model, train_loader, baseline_loss_fn, epochs=EPOCHS, device=device, name="Baseline-MSE-LSTM"
    )

    # -------------------------------------------------------------
    # 4. Model 2 (Proposed): TariffAware-Net trained on DiffTariff Loss
    # -------------------------------------------------------------
    torch.manual_seed(42)
    tariff_model = LSTMForecaster(input_size=len(all_cols)).to(device)
    tariff_loss_fn = TariffAwareLoss(
        thresholds=[100.0, 300.0, 500.0],
        rates=[3.44, 7.57, 10.34, 11.76],
        duty_pct=16.0,
        lambda_fin=0.02,
        lambda_boundary=0.02,
        tau=5.0,
    )
    tariff_model = train_single_model(
        tariff_model, train_loader, tariff_loss_fn, epochs=EPOCHS, device=device, name="TariffAware-Net"
    )

    # -------------------------------------------------------------
    # 5. Dual Backtesting on Test Set
    # -------------------------------------------------------------
    baseline_model.eval()
    tariff_model.eval()
    with torch.no_grad():
        preds_baseline = baseline_model(X_test_tensor).cpu().numpy()
        preds_tariff = tariff_model(X_test_tensor).cpu().numpy()

    # Clip to non-negative power
    preds_baseline = np.clip(preds_baseline, 0.0, None)
    preds_tariff = np.clip(preds_tariff, 0.0, None)

    # Save Predictions CSV
    preds_df = pd.DataFrame({
        "Datetime": test_datetimes,
        "Actual": y_test,
        "Baseline_Pred": preds_baseline,
        "TariffAware_Pred": preds_tariff,
    })
    preds_df.to_csv(PREDICTIONS_PATH, index=False)
    # Legacy predictions file for backwards compatibility
    preds_df[["Datetime", "Actual", "TariffAware_Pred"]].rename(columns={"TariffAware_Pred": "Predicted"}).to_csv(
        os.path.join(OUTPUTS_DIR, "predictions.csv"), index=False
    )

    # -------------------------------------------------------------
    # 6. Comprehensive Dual Evaluation (Physical & Financial)
    # -------------------------------------------------------------
    plan = DISCOM_PRESETS["Maharashtra (MSEDCL-style, Domestic)"]
    
    fin_baseline = evaluate_financial_metrics(
        pd.Series(y_test, index=test_datetimes),
        pd.Series(preds_baseline, index=test_datetimes),
        plan=plan,
        window_hours=168,
    )
    fin_tariff = evaluate_financial_metrics(
        pd.Series(y_test, index=test_datetimes),
        pd.Series(preds_tariff, index=test_datetimes),
        plan=plan,
        window_hours=168,
    )

    # Physical Metrics
    b_rmse = np.sqrt(mean_squared_error(y_test, preds_baseline))
    b_mae = mean_absolute_error(y_test, preds_baseline)
    b_r2 = r2_score(y_test, preds_baseline)

    t_rmse = np.sqrt(mean_squared_error(y_test, preds_tariff))
    t_mae = mean_absolute_error(y_test, preds_tariff)
    t_r2 = r2_score(y_test, preds_tariff)

    # Save Benchmark Metrics
    metrics_summary = pd.DataFrame([
        {
            "Model": "Baseline LSTM (MSE Loss)",
            "Physical_RMSE_kW": round(b_rmse, 4),
            "Physical_MAE_kW": round(b_mae, 4),
            "R2_Score": round(b_r2, 4),
            "Financial_MAE_INR": round(fin_baseline.financial_mae_inr, 2),
            "Financial_RMSE_INR": round(fin_baseline.financial_rmse_inr, 2),
            "Slab_Classification_Accuracy_Pct": round(fin_baseline.slab_classification_accuracy * 100, 1),
            "Max_Slab_Shock_INR": round(fin_baseline.max_rupee_shock, 2),
        },
        {
            "Model": "Proposed TariffAware-Net (DiffTariff Loss)",
            "Physical_RMSE_kW": round(t_rmse, 4),
            "Physical_MAE_kW": round(t_mae, 4),
            "R2_Score": round(t_r2, 4),
            "Financial_MAE_INR": round(fin_tariff.financial_mae_inr, 2),
            "Financial_RMSE_INR": round(fin_tariff.financial_rmse_inr, 2),
            "Slab_Classification_Accuracy_Pct": round(fin_tariff.slab_classification_accuracy * 100, 1),
            "Max_Slab_Shock_INR": round(fin_tariff.max_rupee_shock, 2),
        },
    ])
    metrics_summary.to_csv(METRICS_PATH, index=False)

    print("\n" + "=" * 75)
    print("[ACADEMIC RESEARCH BENCHMARK: BASELINE vs. PROPOSED TARIFF-AWARE AI]")
    print("=" * 75)
    print(metrics_summary.to_string(index=False))
    print("=" * 75)

    # Financial improvement calculation
    if fin_baseline.financial_mae_inr > 0:
        fin_reduction = ((fin_baseline.financial_mae_inr - fin_tariff.financial_mae_inr) / fin_baseline.financial_mae_inr) * 100
        print(f"[Result] Financial Regret Reduction by Proposed Model: {fin_reduction:.1f}%")
        print(f"[Result] Slab Accuracy Improvement: {fin_tariff.slab_classification_accuracy*100 - fin_baseline.slab_classification_accuracy*100:+.1f}%")

    # 7. Save Weights & Scaler
    torch.save(baseline_model.state_dict(), BASELINE_MODEL_PATH)
    torch.save(tariff_model.state_dict(), TARIFF_MODEL_PATH)
    torch.save(tariff_model.state_dict(), LEGACY_MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)

    print(f"\n[Artifacts Saved]")
    print(f" - Baseline Model: {BASELINE_MODEL_PATH}")
    print(f" - TariffAware Model: {TARIFF_MODEL_PATH}")
    print(f" - Scaler: {SCALER_PATH}")
    print(f" - Benchmark Metrics: {METRICS_PATH}")
    print(f" - Predictions: {PREDICTIONS_PATH}")


if __name__ == "__main__":
    main()
