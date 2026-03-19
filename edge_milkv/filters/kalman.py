"""
Adaptive Kalman Filtering for AI-Driven Battery Monitoring System

Provides 1-D scalar Kalman filtering for real-time sensor noise reduction and state estimation.
Used for smoothing:
- Battery core temperature readings (noisy NTC thermistor ADC)
- Voltage measurements (ADC quantization noise, ripple)
- Current measurements (hall sensor offset drift)

Filter equation: x_new = x_old + K * (measurement - x_old)
- K (Kalman gain) adapts based on process noise (Q) and measurement noise (R)
- Higher Q: Trust sensor more, faster response to real changes
- Higher R: Trust prior state more, smoother output

Typical settings:
- Temperature: Q=0.01, R=1.0 (strong smoothing, thermal inertia)
- Voltage: Q=0.05, R=0.5 (moderate smoothing)
- Current: Q=0.1, R=0.2 (fast response to load changes)
"""


class ScalarKalmanFilter:
    def __init__(self, q: float = 0.01, r: float = 1.0, p: float = 1.0):
        self.q = q
        self.r = r
        self.p = p
        self.x = None

    def update(self, measurement: float) -> float:
        if self.x is None:
            self.x = measurement
            return self.x

        self.p = self.p + self.q
        k = self.p / (self.p + self.r)
        self.x = self.x + k * (measurement - self.x)
        self.p = (1 - k) * self.p
        return self.x
