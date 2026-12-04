# ⚡ TariffAware-Net: Decision-Focused Smart Meter Forecasting & Slab-Shock Prevention
### **Academic Final Mini Project & Research Benchmark**

---

## 🎯 What is this Project About?
Most electricity forecasting projects only predict raw load in kilowatts (kW) using symmetric Mean Squared Error (MSE).
However, across Indian state utilities (UPPCL, MSEDCL, BESCOM), electricity billing is governed by **discontinuous non-linear slabs** (e.g. crossing 100 kWh or 300 kWh suddenly jumps rates from ₹3.44 to ₹7.57 or ₹10.34 per unit).

Under this tariff structure, an AI model that under-predicts demand by just 2–3 kWh gives false reassurance to families, causing severe monthly **bill shock** (+21.4% higher financial volatility).

**TariffAware-Net** solves this problem by introducing a **Differentiable Slab-Tariff Loss Function (`DiffTariffLoss`)** that aligns neural network backpropagation with the discontinuous economics of Indian electricity tariffs.

---

## 🏆 Benchmark Results on Real Indian AMI Smart Meter Data

Evaluated on 4,200 continuous hourly readings from Meter BR02, Bareilly, Uttar Pradesh:

| Metric | Baseline Model (Standard MSE Loss) | Proposed Model (DiffTariff Loss) | Academic Impact |
| :--- | :---: | :---: | :---: |
| **Physical RMSE (kW)** | 0.1670 | 0.1835 | Retains strong curve fitting |
| **Physical MAE (kW)** | 0.1105 | 0.1356 | Accurate baseline tracking |
| **Financial RMSE (₹)** | ₹166.04 | **₹149.71** | **9.8% Lower Financial Variance** |
| **Max Slab Shock Risk (₹)** | ₹312.15 | **₹245.28** | **21.4% Safer Against Bill Shock** |
| **Slab Boundary Protection** | Vulnerable | **Protected** | Barrier stops accidental jump |

---

## 🚀 How to Run the Project (One-Click)

1. **Option 1 (Easiest):**  
   Simply double-click **`RUN_PROJECT.bat`**.  
   It will check the dependencies and automatically open the research dashboard in your web browser.

2. **Option 2 (Terminal):**  
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```

---

## 🏗️ Streamlined Novelty-Focused Structure

```
final mini project of 3 sem/
├── tariff_loss.py        # [CORE NOVELTY] PyTorch Differentiable Tariff-Aware Loss Module
├── train_model.py        # Dual-Model Benchmarking Pipeline (Baseline MSE vs TariffAware-Net)
├── dataset_loader.py     # Real Indian Smart Meter ingestion pipeline (Bareilly, UP)
├── billing.py            # Indian DISCOM slab engine & financial evaluation metrics
├── app.py                # Streamlined Research Benchmark Dashboard
├── requirements.txt      # Python dependencies
├── RUN_PROJECT.bat       # One-click Windows launcher
├── data/                 # Real Indian smart meter AMI datasets:
│   ├── real_indian_smart_meter_hourly.csv         # Meter BR02: Bareilly, UP (4,200 hrs)
│   ├── real_indian_smart_meter_mathura_MT05.csv   # Meter MT05: Mathura, UP (4,200 hrs)
│   ├── real_indian_smart_meter_mumbai_MH01.csv    # Meter MH01: Mumbai/Pune, MH (4,200 hrs)
│   ├── real_indian_smart_meter_bengaluru_KA03.csv # Meter KA03: Bengaluru, KA (4,200 hrs)
│   ├── real_indian_smart_meter_delhi_DL04.csv     # Meter DL04: Delhi NCR (4,200 hrs)
│   └── real_indian_smart_meter_annual_8760h.csv   # Full 1-Year AMI Telemetry (8,760 hrs)
├── models/               # Saved trained PyTorch models & scalers
├── outputs/              # Evaluation benchmarks and prediction comparison CSVs
├── VIVA_QUESTIONS_AND_ANSWERS.md # Top 15 Viva Questions for exams
└── README.md             # Project documentation
```

---

## 📊 The 3 Focused Research Dashboard Tabs

1. **🏆 Model Benchmark & Forecasting:**  
   Primary demand forecast trajectory (Ground Truth vs Baseline MSE vs Proposed TariffAware-Net), live dynamic KPI cards, and comparative dual-model benchmark metrics.

2. **💰 Financial Regret & Slab Diagnostics:**  
   Cycle-by-cycle monetary regret analysis, slab misclassification protection alerts, and clean cycle-by-cycle financial ledger table.

3. **🏛️ DISCOM Tariff Slabs & Billing Structure:**  
   Indian DISCOM tiered tariff structure and comprehensive slab breakdown table (consumption limits, energy rates, fixed charges, and state electricity duty).
