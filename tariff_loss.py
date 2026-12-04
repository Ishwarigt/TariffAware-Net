"""
tariff_loss.py
--------------
Novel Differentiable Tariff-Aware Loss Function (DiffTariff Loss)
for Training Deep Learning Models under Non-Linear Tiered Electricity Pricing.

Formulated for Indian DISCOM slab structures (MSEDCL, UPPCL, BESCOM, BRPL).

Academic Innovation:
Standard machine learning models optimize symmetric physical error (MSE / MAE in kW).
However, in tiered electricity tariffs, prediction errors across slab boundaries
incur sharp financial penalties (bill shock). 

DiffTariff Loss bridges the gap between physical forecasting and economic regret by:
  1. Formulating a continuous, smooth relaxation of the piecewise-linear DISCOM bill
     using temperature-scaled Softplus functions.
  2. Penalizing financial regret: Normalized Squared Monetary Error ((Bill(y) - Bill(y_hat)) / 100)^2.
  3. Injecting a Slab Boundary Barrier Penalty that heavily penalizes errors near
     critical tariff thresholds (e.g., 100 kWh, 300 kWh) using a smooth sigmoid cross-product.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import List, Tuple, Optional


class DifferentiableSlabBill(nn.Module):
    """
    Computes a smooth, infinitely differentiable approximation of the Indian DISCOM
    slab electricity bill function.
    
    Piecewise linear energy charge identity:
        EC(u) = r_1 * u + sum_{k=1}^K (r_{k+1} - r_k) * ReLU(u - T_k)
        
    Smooth relaxation replacing ReLU with temperature-scaled Softplus:
        EC_smooth(u) = r_1 * u + sum_{k=1}^K (r_{k+1} - r_k) * tau * ln(1 + exp((u - T_k) / tau))
    """
    def __init__(
        self,
        thresholds: List[float] = [100.0, 300.0, 500.0],
        rates: List[float] = [3.44, 7.57, 10.34, 11.76],
        duty_pct: float = 16.0,
        tau: float = 3.0,  # Temperature smoothing factor
    ):
        super().__init__()
        assert len(rates) == len(thresholds) + 1, "Rates must have 1 more element than thresholds"
        
        self.register_buffer("thresholds", torch.tensor(thresholds, dtype=torch.float32))
        self.register_buffer("rates", torch.tensor(rates, dtype=torch.float32))
        
        rate_diffs = [rates[i+1] - rates[i] for i in range(len(thresholds))]
        self.register_buffer("rate_diffs", torch.tensor(rate_diffs, dtype=torch.float32))
        
        self.duty_multiplier = 1.0 + (duty_pct / 100.0)
        self.tau = tau

    def forward(self, consumption: torch.Tensor) -> torch.Tensor:
        """
        consumption: Tensor of energy consumption in kWh (can be any shape)
        Returns: Differentiable bill in INR (same shape)
        """
        u = consumption
        r1 = self.rates[0]
        base_charge = r1 * u
        
        # Softplus smoothing: tau * ln(1 + exp((u - T_k) / tau))
        beta = 1.0 / self.tau
        slab_adjustments = torch.zeros_like(u)
        for k in range(len(self.thresholds)):
            Tk = self.thresholds[k]
            diff = self.rate_diffs[k]
            smooth_excess = F.softplus(u - Tk, beta=beta)
            slab_adjustments = slab_adjustments + diff * smooth_excess
            
        total_energy_charge = (base_charge + slab_adjustments) * self.duty_multiplier
        return total_energy_charge


class TariffAwareLoss(nn.Module):
    """
    Composite Loss Function for Tariff-Aware Deep Learning:
    
        L_total = L_MSE + lambda_fin * L_Financial_Regret + lambda_boundary * L_Slab_Jump
        
    Parameters:
      - lambda_fin: Weight for normalized monetary regret (default: 0.05)
      - lambda_boundary: Weight for slab boundary crossing penalty (default: 0.05)
      - cycle_hours: Scales hourly kW predictions to estimated monthly cycle
                     equivalent (default: 720.0 hours = 30 days).
    """
    def __init__(
        self,
        thresholds: List[float] = [100.0, 300.0, 500.0],
        rates: List[float] = [3.44, 7.57, 10.34, 11.76],
        duty_pct: float = 16.0,
        lambda_fin: float = 0.05,
        lambda_boundary: float = 0.05,
        tau: float = 5.0,
        cycle_hours: float = 720.0,
    ):
        super().__init__()
        self.lambda_fin = lambda_fin
        self.lambda_boundary = lambda_boundary
        self.cycle_hours = cycle_hours
        self.tau = tau
        
        self.bill_fn = DifferentiableSlabBill(
            thresholds=thresholds,
            rates=rates,
            duty_pct=duty_pct,
            tau=tau,
        )

    def forward(self, y_pred: torch.Tensor, y_true: torch.Tensor) -> Tuple[torch.Tensor, dict]:
        # 1. Physical error (in kW / normalized units)
        loss_mse = F.mse_loss(y_pred, y_true)
        
        # 2. Scale batch mean power to estimated monthly cycle energy (kWh)
        # Macro-economic constraint: Ensures the cumulative monthly trajectory tracks the actual billing tier
        y_pred_cycle = torch.clamp(y_pred.mean() * self.cycle_hours, min=0.0)
        y_true_cycle = torch.clamp(y_true.mean() * self.cycle_hours, min=0.0)
        
        bill_pred = self.bill_fn(y_pred_cycle)
        bill_true = self.bill_fn(y_true_cycle)
        
        # Normalized Squared Monetary Error: ((Bill_pred - Bill_true) / 100 INR)^2
        loss_financial = ((bill_pred - bill_true) / 100.0) ** 2
        
        # 3. Slab Boundary Penalty
        # Heavily penalizes when the batch trajectory is projected to jump across a slab boundary
        loss_boundary = torch.tensor(0.0, device=y_pred.device)
        for k in range(len(self.bill_fn.thresholds)):
            Tk = self.bill_fn.thresholds[k]
            step_jump = self.bill_fn.rate_diffs[k]
            
            p_true = torch.sigmoid((y_true_cycle - Tk) / self.tau)
            p_pred = torch.sigmoid((y_pred_cycle - Tk) / self.tau)
            
            # (p_true - p_pred)^2 is 0 when both are on same side, ~1 when crossing
            slab_jump_penalty = (step_jump / 5.0) * ((p_true - p_pred) ** 2)
            loss_boundary = loss_boundary + slab_jump_penalty
            
        loss_total = (
            loss_mse +
            self.lambda_fin * loss_financial +
            self.lambda_boundary * loss_boundary
        )
        
        metrics = {
            "loss_total": loss_total.item(),
            "loss_mse": loss_mse.item(),
            "loss_financial": loss_financial.item(),
            "loss_boundary": loss_boundary.item(),
        }
        return loss_total, metrics
