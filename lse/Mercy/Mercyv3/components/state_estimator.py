"""
State Estimator with Extended Kalman Filter (EKF)

Estimates robot pose [x, y, θ, v, ω] from noisy sensors.
Tracks innovation vector for novelty computation (FEP epistemic value).

Based on Mercy V3 specification, adapted for PyBullet Husky robot.
"""

import numpy as np
from typing import Dict, Optional, Tuple
import time


class StateEstimator:
    """
    Extended Kalman Filter for robot localization.
    
    State: x = [x, y, θ, v, ω]^T
           (position, heading, velocity, angular velocity)
    
    Sensors:
    - Wheel encoders (odometry): 50Hz
    - Ground truth from PyBullet (simulates Lidar): Variable
    
    Budget: 6ms per update (50Hz = 20ms total, 30% for estimation)
    """
    
    # ==================== HYPERPARAMETERS ====================
    STATE_DIM = 5              # [x, y, θ, v, ω]
    PROCESS_NOISE = 0.1        # Motion model uncertainty
    MEASUREMENT_NOISE = 0.2    # Sensor noise (simulated lidar accuracy)
    INITIAL_UNCERTAINTY = 1.0  # P(0) diagonal
    
    def __init__(self):
        """Initialize state estimator."""
        # State estimate: x̂ = [x, y, θ, v, ω]
        self.state = np.zeros(self.STATE_DIM)
        
        # Covariance: P (uncertainty)
        self.covariance = np.eye(self.STATE_DIM) * self.INITIAL_UNCERTAINTY
        
        # Process noise: Q
        self.Q = np.eye(self.STATE_DIM) * self.PROCESS_NOISE
        
        # Measurement noise: R (for position measurements)
        self.R = np.eye(3) * self.MEASUREMENT_NOISE  # [x, y, θ] from sensors
        
        # Innovation (for novelty computation)
        self.innovation = np.zeros(3)
        self.innovation_magnitude = 0.0
        
        # Timestamp tracking
        self.last_update_time = time.time()
        
    # ==================== PREDICTION STEP ====================
    
    def predict(self, control_input: Dict[str, float], dt: float):
        """
        EKF Prediction Step: Propagate state forward using motion model.
        
        Motion model (unicycle for differential drive robot):
        x(t+1) = x(t) + v·cos(θ)·dt
        y(t+1) = y(t) + v·sin(θ)·dt
        θ(t+1) = θ(t) + ω·dt
        v(t+1) = v_cmd (commanded velocity)
        ω(t+1) = ω_cmd (commanded angular velocity)
        
        Args:
            control_input: {'velocity': float, 'angular': float}
            dt: time step (seconds)
        
        Runtime: ~1-2ms
        """
        
        x, y, theta, v, omega = self.state
        
        # Control inputs
        v_cmd = control_input.get('velocity', 0.0)
        omega_cmd = control_input.get('angular', 0.0)
        
        # Predict next state (nonlinear motion model)
        x_new = x + v * np.cos(theta) * dt
        y_new = y + v * np.sin(theta) * dt
        theta_new = theta + omega * dt
        v_new = v_cmd  # Assume instantaneous velocity change
        omega_new = omega_cmd
        
        # Wrap theta to [-π, π]
        theta_new = np.arctan2(np.sin(theta_new), np.cos(theta_new))
        
        # Update state
        self.state = np.array([x_new, y_new, theta_new, v_new, omega_new])
        
        # Compute Jacobian F (linearization of motion model)
        F = self._compute_jacobian_F(dt, v, theta)
        
        # Update covariance: P = F·P·F^T + Q
        self.covariance = F @ self.covariance @ F.T + self.Q
    
    def _compute_jacobian_F(self, dt: float, v: float, theta: float) -> np.ndarray:
        """
        Jacobian of motion model w.r.t. state.
        
        ∂f/∂x where f is the motion model.
        """
        F = np.eye(self.STATE_DIM)
        
        # ∂x/∂θ = -v·sin(θ)·dt
        F[0, 2] = -v * np.sin(theta) * dt
        
        # ∂y/∂θ = v·cos(θ)·dt
        F[1, 2] = v * np.cos(theta) * dt
        
        # ∂x/∂v = cos(θ)·dt
        F[0, 3] = np.cos(theta) * dt
        
        # ∂y/∂v = sin(θ)·dt
        F[1, 3] = np.sin(theta) * dt
        
        # ∂θ/∂ω = dt
        F[2, 4] = dt
        
        return F
    
    # ==================== CORRECTION STEP ====================
    
    def update(self, measurement: Optional[np.ndarray]):
        """
        EKF Update Step: Correct state with sensor measurement.
        
        Measurement: z = [x_obs, y_obs, θ_obs] from sensors/ground truth
        
        Args:
            measurement: np.array([x, y, θ]) or None
        
        Runtime: ~2-3ms
        """
        
        if measurement is None:
            # No measurement this cycle
            self.innovation = np.zeros(3)
            self.innovation_magnitude = 0.0
            return
        
        # Predicted measurement: h(x̂)
        # (In simple case: we directly observe pose)
        h = self.state[:3]  # [x, y, θ]
        
        # Innovation: y = z - h(x̂)
        self.innovation = measurement - h
        
        # Wrap angle innovation to [-π, π]
        self.innovation[2] = np.arctan2(
            np.sin(self.innovation[2]),
            np.cos(self.innovation[2])
        )
        
        # Innovation magnitude (for novelty)
        self.innovation_magnitude = np.linalg.norm(self.innovation)
        
        # Measurement Jacobian H (∂h/∂x)
        H = np.zeros((3, self.STATE_DIM))
        H[:3, :3] = np.eye(3)  # Direct observation of position
        
        # Innovation covariance: S = H·P·H^T + R
        S = H @ self.covariance @ H.T + self.R
        
        # Kalman gain: K = P·H^T·S^(-1)
        try:
            K = self.covariance @ H.T @ np.linalg.inv(S)
        except np.linalg.LinAlgError:
            # Singular matrix, skip update
            return
        
        # Update state: x̂ = x̂ + K·y
        self.state = self.state + K @ self.innovation
        
        # Update covariance: P = (I - K·H)·P
        I_KH = np.eye(self.STATE_DIM) - K @ H
        self.covariance = I_KH @ self.covariance
    
    # ==================== GETTERS ====================
    
    def get_pose(self) -> np.ndarray:
        """
        Return current pose estimate [x, y, θ].
        
        Returns:
            np.array([x, y, θ])
        """
        return self.state[:3].copy()
    
    def get_velocity(self) -> np.ndarray:
        """
        Return current velocity estimate [v, ω].
        
        Returns:
            np.array([v, ω])
        """
        return self.state[3:].copy()
    
    def get_full_state(self) -> np.ndarray:
        """
        Return full state [x, y, θ, v, ω].
        
        Returns:
            np.array([x, y, θ, v, ω])
        """
        return self.state.copy()
    
    def get_uncertainty(self) -> float:
        """
        Return scalar uncertainty metric.
        
        Uses trace of position covariance (sum of variances).
        
        Returns:
            Scalar uncertainty value
        """
        position_cov = self.covariance[:2, :2]  # x, y only
        return float(np.trace(position_cov))
    
    def get_covariance(self) -> np.ndarray:
        """
        Return full covariance matrix.
        
        Returns:
            5x5 covariance matrix
        """
        return self.covariance.copy()
    
    def get_innovation(self) -> np.ndarray:
        """
        Return innovation vector (for novelty computation).
        
        Innovation = measurement - prediction
        
        Returns:
            np.array([innovation_x, innovation_y, innovation_θ])
        """
        return self.innovation.copy()
    
    def get_innovation_magnitude(self) -> float:
        """
        Return innovation magnitude (for novelty).
        
        Returns:
            ||innovation|| (L2 norm)
        """
        return float(self.innovation_magnitude)
    
    # ==================== DIAGNOSTICS ====================
    
    def get_diagnostics(self) -> Dict:
        """
        Get diagnostic information.
        
        Returns:
            Dictionary with state, covariance, innovation info
        """
        return {
            'state': self.state.copy(),
            'pose': self.get_pose(),
            'velocity': self.get_velocity(),
            'uncertainty': self.get_uncertainty(),
            'innovation': self.innovation.copy(),
            'innovation_magnitude': self.innovation_magnitude,
            'covariance_trace': np.trace(self.covariance),
        }
    
    def reset(self, initial_pose: Optional[np.ndarray] = None):
        """
        Reset estimator state.
        
        Args:
            initial_pose: Optional [x, y, θ] to set initial position
        """
        self.state = np.zeros(self.STATE_DIM)
        if initial_pose is not None:
            self.state[:3] = initial_pose
        
        self.covariance = np.eye(self.STATE_DIM) * self.INITIAL_UNCERTAINTY
        self.innovation = np.zeros(3)
        self.innovation_magnitude = 0.0
        self.last_update_time = time.time()

