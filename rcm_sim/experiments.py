"""Shared-input, deterministic target generation and constrained stepping."""
from dataclasses import asdict
from time import perf_counter
import numpy as np
from scipy.optimize import minimize
from .model import (Config, initial_state, direction, tip_normalized,
                    rcm_residual, rcm_jacobian, common_inequalities,
                    common_jacobian, global_bounds, step_limits,
                    objective_and_gradient)

METHODS = {
    'tracking': {'label': '仅跟踪', 'hard': False, 'penalty': False, 'smooth': False},
    'penalty': {'label': 'RCM惩罚法', 'hard': False, 'penalty': True, 'smooth': False},
    'hard': {'label': 'RCM显式约束', 'hard': True, 'penalty': False, 'smooth': False},
    'smooth': {'label': 'RCM约束+平滑', 'hard': True, 'penalty': False, 'smooth': True},
}
SCENARIOS = {
    'arc': '平滑往返轨迹',
    'noisy': '带定位噪声的八字轨迹',
    'corners': '带转角的折线路径',
    'unreachable': '部分超出可达范围的目标',
}


def make_scenario(name, cfg, seed=None):
    if name not in SCENARIOS:
        raise ValueError(f'Unknown scenario: {name}')
    n = round(cfg.duration_s/cfg.dt_s) + 1
    time = np.linspace(0., cfg.duration_s, n)
    tau = time/cfg.duration_s
    phase = 2*np.pi*(3*tau**2 - 2*tau**3)
    start = tip_normalized(initial_state(cfg))*cfg.length_m
    if name == 'arc':
        angle = -.18 + .42*np.sin(phase)
        depth = cfg.length_m - .11 + .012*(1-np.cos(phase))
        reference = np.c_[depth*np.sin(angle), depth*np.cos(angle)]
    elif name == 'noisy':
        reference = start + np.c_[.042*np.sin(phase), .018*np.sin(2*phase)]
    elif name == 'corners':
        offsets = np.array([[0,0],[.055,0],[.055,.025],[-.015,.025],[0,0]])
        knots = np.linspace(0, cfg.duration_s, len(offsets))
        reference = start + np.c_[np.interp(time, knots, offsets[:,0]),
                                  np.interp(time, knots, offsets[:,1])]
    else:
        # Large lateral excursion cannot be tracked under RCM/angle limits.
        reference = start + np.c_[.30*(1-np.cos(phase))*.5,
                                  .010*np.sin(phase)]
    observed = reference.copy()
    if name == 'noisy':
        rng = np.random.default_rng(cfg.seed if seed is None else seed)
        observed[1:] += rng.normal(0, cfg.noise_std_m, (n-1, 2))
    return time, reference, observed


def simulate(cfg, scenario, method, seed=None, penalty_override=None,
             smooth_override=None):
    spec = METHODS[method]
    time, reference, observed = make_scenario(scenario, cfg, seed)
    penalty = cfg.penalty_weight if spec['penalty'] else 0.
    smooth = cfg.smooth_weight if spec['smooth'] else 0.
    if penalty_override is not None:
        penalty = penalty_override
    if smooth_override is not None:
        smooth = smooth_override
    z = initial_state(cfg)
    previous_step = np.zeros(3)
    lo, hi = global_bounds(cfg)
    limit = step_limits(cfg)
    states, rows = [z.copy()], []
    messages = []
    for k in range(1, len(time)):
        prev = z.copy()
        step_before = previous_step.copy()
        bounds = list(zip(np.maximum(lo, prev-limit), np.minimum(hi, prev+limit)))
        constraints = [{'type':'ineq',
                        'fun':lambda x:common_inequalities(x,cfg),
                        'jac':lambda x:common_jacobian(x,cfg)}]
        if spec['hard']:
            constraints.append({'type':'eq', 'fun':rcm_residual, 'jac':rcm_jacobian})
        def fun(x):
            return objective_and_gradient(x, prev, step_before, observed[k], cfg,
                                          penalty, smooth)
        begin = perf_counter()
        solution = minimize(fun, prev, jac=True, method='SLSQP', bounds=bounds,
                            constraints=constraints,
                            options={'ftol':cfg.solver_ftol,
                                     'maxiter':cfg.max_iterations})
        seconds = perf_counter()-begin
        candidate = solution.x
        hard_error = abs(rcm_residual(candidate)) if spec['hard'] else 0.
        admissible = (np.all(np.isfinite(candidate))
                      and np.min(common_inequalities(candidate,cfg)) >= -1e-8
                      and np.all(candidate >= np.array(bounds)[:,0]-1e-8)
                      and np.all(candidate <= np.array(bounds)[:,1]+1e-8)
                      and hard_error <= 1e-8)
        accepted = bool(solution.success and admissible)
        # On a failed solve, retain the last accepted pose; do not fabricate success.
        z = candidate.copy() if accepted else prev.copy()
        previous_step = z-prev
        states.append(z.copy())
        rows.append({'success':bool(solution.success), 'accepted':accepted,
                     'iterations':int(solution.nit), 'solve_ms':1000*seconds,
                     'objective':fun(z)[0], 'message':str(solution.message)})
        if not accepted:
            messages.append({'step':k, 'message':str(solution.message),
                             'candidate_admissible':bool(admissible)})
    states = np.array(states)
    tips = np.array([tip_normalized(x) for x in states])*cfg.length_m
    rcm = np.array([rcm_residual(x) for x in states])*cfg.length_m
    tracking = np.linalg.norm(tips-reference, axis=1)
    observation_error = np.linalg.norm(tips-observed, axis=1)
    velocity = np.diff(states,axis=0)/cfg.dt_s
    acceleration = np.diff(velocity,axis=0)/cfg.dt_s
    # z mixes dimensionless translation and radians: label this index explicitly.
    delta_velocity_rms = float(np.sqrt(np.mean(np.sum(np.diff(velocity,axis=0)**2,axis=1))))
    actual_v = velocity.copy()
    actual_v[:,:2] *= cfg.length_m
    margins = np.array([common_inequalities(x,cfg) for x in states])
    box_error = max(0., float(np.max(lo-states)), float(np.max(states-hi)))
    speed_error = max(0., float(np.max(np.abs(np.diff(states,axis=0))-limit)))
    metrics = {
        'scenario':scenario, 'method':method,
        'seed':cfg.seed if seed is None else seed,
        'tracking_rmse_mm':float(np.sqrt(np.mean(tracking**2))*1000),
        'tracking_max_mm':float(np.max(tracking)*1000),
        'observed_rmse_mm':float(np.sqrt(np.mean(observation_error**2))*1000),
        'rcm_rms_mm':float(np.sqrt(np.mean(rcm**2))*1000),
        'rcm_max_mm':float(np.max(np.abs(rcm))*1000),
        'velocity_change_rms_index':delta_velocity_rms,
        'tip_acceleration_rms_m_s2':float(np.sqrt(np.mean(np.sum(
            np.diff(tips,n=2,axis=0)**2,axis=1)))/cfg.dt_s**2),
        'solve_mean_ms':float(np.mean([r['solve_ms'] for r in rows])),
        'solve_p95_ms':float(np.percentile([r['solve_ms'] for r in rows],95)),
        'iterations_mean':float(np.mean([r['iterations'] for r in rows])),
        'solver_failures':sum(not r['success'] for r in rows),
        'rejected_steps':len(messages),
        'common_constraint_violation_normalized':max(0.,float(-margins.min())),
        'box_violation_normalized':box_error,
        'step_limit_violation_normalized':speed_error,
        'translation_axis_speed_max_m_s':float(np.max(np.abs(actual_v[:,:2]))),
        'angular_speed_max_rad_s':float(np.max(np.abs(actual_v[:,2]))),
        'penalty_weight':penalty, 'smooth_weight':smooth,
    }
    return {'scenario':scenario, 'method':method, 'time':time,
            'reference':reference, 'observed':observed, 'states':states,
            'tips':tips, 'rcm':rcm, 'tracking':tracking,
            'steps':rows, 'failures':messages, 'metrics':metrics}
