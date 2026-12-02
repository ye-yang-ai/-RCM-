"""Geometry in SI units; optimization variables z=(b_x/L,b_y/L,theta).

The instrument is an independently translated and rotated rigid segment. It is
NOT pivot-parameterized: RCM must be imposed by the controller. This is a
three-DOF virtual Cartesian stage, not a commercial arm or a dynamics model.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np


@dataclass(frozen=True)
class Config:
    length_m: float = 0.24
    dt_s: float = 0.04
    duration_s: float = 8.0
    translation_speed_m_s: float = 0.08
    angular_speed_rad_s: float = 0.9
    smooth_weight: float = 2.0
    effort_weight: float = 0.02
    penalty_weight: float = 20.0
    noise_std_m: float = 0.0008
    seed: int = 42
    max_iterations: int = 100
    solver_ftol: float = 1e-11

    def __post_init__(self):
        values = list(self.__dict__.values())
        if not all(np.isfinite(v) for v in values):
            raise ValueError('Configuration values must be finite.')
        if not 0.20 <= self.length_m <= 0.35:
            raise ValueError('This workspace requires length_m in [0.20, 0.35].')
        if self.dt_s <= 0 or self.duration_s < 4 * self.dt_s:
            raise ValueError('Need positive dt_s and duration_s >= 4*dt_s.')
        ratio = self.duration_s / self.dt_s
        if not np.isclose(ratio, round(ratio)):
            raise ValueError('duration_s must be a multiple of dt_s.')
        if self.translation_speed_m_s <= 0 or self.angular_speed_rad_s <= 0:
            raise ValueError('Speed limits must be positive.')
        if min(self.smooth_weight, self.effort_weight, self.penalty_weight,
               self.noise_std_m) < 0:
            raise ValueError('Weights and noise must be nonnegative.')
        if self.effort_weight <= 0 or self.max_iterations < 1 or self.solver_ftol <= 0:
            raise ValueError('Need positive effort_weight, max_iterations and ftol.')
        if not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError('seed must be a nonnegative integer.')

    @classmethod
    def load(cls, path: Path):
        return cls(**json.loads(path.read_text(encoding='utf-8')))


def direction(theta):
    return np.array([np.sin(theta), np.cos(theta)])


def tip_normalized(z):
    return z[:2] + direction(z[2])


def tip_jacobian(z):
    return np.array([[1., 0., np.cos(z[2])], [0., 1., -np.sin(z[2])]])


def rcm_residual(z):
    """Signed point-to-axis distance / L; port is the origin."""
    n = np.array([np.cos(z[2]), -np.sin(z[2])])
    return float(n @ z[:2])


def rcm_jacobian(z):
    s, c = np.sin(z[2]), np.cos(z[2])
    return np.array([c, -s, -s*z[0]-c*z[1]])


def axial_distance(z):
    """Distance from base to port's axis projection, divided by L."""
    return float(-direction(z[2]) @ z[:2])


def common_inequalities(z, cfg):
    """All methods: projection lies on segment, base outside and tip inside.

    Box bounds additionally enforce base y<0. Return margins >=0.
    """
    d = axial_distance(z)
    return np.array([d - 0.06/cfg.length_m,
                     0.18/cfg.length_m - d,
                     tip_normalized(z)[1] - 0.02/cfg.length_m])


def common_jacobian(z, cfg):
    s, c = np.sin(z[2]), np.cos(z[2])
    grad = np.array([-s, -c, -c*z[0]+s*z[1]])
    return np.vstack([grad, -grad, tip_jacobian(z)[1]])


def global_bounds(cfg):
    return (np.array([-.12/cfg.length_m, -.18/cfg.length_m, -.75]),
            np.array([ .12/cfg.length_m, -.04/cfg.length_m,  .75]))


def step_limits(cfg):
    return cfg.dt_s * np.array([cfg.translation_speed_m_s/cfg.length_m,
                               cfg.translation_speed_m_s/cfg.length_m,
                               cfg.angular_speed_rad_s])


def initial_state(cfg):
    theta = -0.18
    return np.r_[-0.11/cfg.length_m * direction(theta), theta]


def objective_and_gradient(z, previous, previous_step, target, cfg,
                           penalty=0., smooth=0.):
    """Dimensionless tracking + increment effort + increment-change + RCM."""
    err = tip_normalized(z) - target/cfg.length_m
    step = z - previous
    change = step - previous_step
    r = rcm_residual(z)
    value = .5*(err@err + cfg.effort_weight*(step@step)
                + smooth*(change@change) + penalty*r*r)
    grad = (tip_jacobian(z).T@err + cfg.effort_weight*step
            + smooth*change + penalty*r*rcm_jacobian(z))
    return float(value), grad
