"""
Recursive Least Squares Adaptive Filtering for AI-Driven Battery Monitoring System

Provides online linear regression for real-time feature estimation and trend detection.
Used to adaptively model:
- Voltage degradation (SOC discharge curve tracking)
- Temperature rise dynamics (correlation with current and time)
- Current ripple and switching noise filtering
- Load-dependent behavior characterization

RLS advantages over standard Kalman:
- Tracks non-stationary dynamics (degradation, aging effects)
- Estimates linear coefficients (not just signal smoothing)
- Forgetting factor λ maintains recency weighting (0.99 = 1% weight decay per cycle)
- Confidence bounds available via P matrix diagonal

Adaptation mechanism:
- theta: Estimated linear coefficients
- P: Covariance matrix (inverse Hessian), inverts and recomputes each cycle
- Forgetting λ < 1.0 causes old data to decay exponentially
- delta: Initial covariance scaling (larger = more uncertainty, slower learning)
"""

import numpy as np


class RecursiveLeastSquares:
    def __init__(self, n_features: int = 2, forgetting: float = 0.99, delta: float = 1000.0):
        self.n_features = n_features
        self.lambda_ = forgetting
        self.theta = np.zeros((n_features, 1))
        self.p = np.eye(n_features) * delta

    def update(self, x_vec: np.ndarray, y_val: float):
        x = x_vec.reshape(-1, 1)
        y = np.array([[y_val]])

        gain_num = self.p @ x
        gain_den = self.lambda_ + (x.T @ self.p @ x)
        k = gain_num / gain_den

        err = y - (x.T @ self.theta)
        self.theta = self.theta + k * err
        self.p = (self.p - (k @ x.T @ self.p)) / self.lambda_

        y_hat = float((x.T @ self.theta)[0, 0])
        residual = float(y_val - y_hat)
        return {
            "theta": self.theta.flatten().tolist(),
            "y_hat": y_hat,
            "residual": residual,
        }
