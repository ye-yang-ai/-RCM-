"""Independent geometry/derivative checks and controller failure behavior."""
from types import SimpleNamespace
import numpy as np
import pytest
from rcm_sim.model import (Config, initial_state, tip_normalized, tip_jacobian,
                           rcm_residual, rcm_jacobian, common_inequalities,
                           common_jacobian, objective_and_gradient,
                           step_limits, global_bounds)
from rcm_sim.experiments import simulate, make_scenario


def finite_difference(fun,z,h=1e-6):
    return np.stack([(np.asarray(fun(z+np.eye(3)[i]*h))-
                      np.asarray(fun(z-np.eye(3)[i]*h)))/(2*h)
                     for i in range(3)],axis=-1)


def test_analytic_derivatives_against_independent_finite_differences():
    cfg=Config()
    z=np.array([.12,-.46,.3])
    np.testing.assert_allclose(tip_jacobian(z),finite_difference(tip_normalized,z),atol=1e-8)
    np.testing.assert_allclose(rcm_jacobian(z),finite_difference(rcm_residual,z),atol=1e-8)
    np.testing.assert_allclose(common_jacobian(z,cfg),finite_difference(lambda x:common_inequalities(x,cfg),z),atol=1e-8)
    fun=lambda x:objective_and_gradient(x,z-.01,np.array([.01,-.01,.02]),np.array([.03,.12]),cfg,20,2)
    np.testing.assert_allclose(fun(z)[1],finite_difference(lambda x:fun(x)[0],z),atol=1e-8)


def test_segment_distance_matches_rcm_formula():
    cfg=Config(); z=np.array([.15,-.45,.27]);L=cfg.length_m
    base=z[:2]*L;tip=tip_normalized(z)*L
    v=tip-base
    fraction=np.clip(-base@v/(v@v),0,1)
    closest=base+fraction*v
    assert 0<fraction<1
    np.testing.assert_allclose(np.linalg.norm(closest),abs(rcm_residual(z))*L,atol=1e-12)


def test_initial_pose_is_feasible_and_reference_starts_there():
    c=Config();z=initial_state(c)
    assert abs(rcm_residual(z))<1e-14
    assert min(common_inequalities(z,c))>0
    for name in ['arc','noisy','corners','unreachable']:
        _,ref,obs=make_scenario(name,c)
        np.testing.assert_allclose(ref[0],tip_normalized(z)*c.length_m)
        np.testing.assert_array_equal(ref[0],obs[0])


def test_noise_is_shared_and_reproducible():
    c=Config()
    t,ref,a=make_scenario('noisy',c,42)
    _,_,b=make_scenario('noisy',c,42)
    _,_,other=make_scenario('noisy',c,43)
    np.testing.assert_array_equal(a,b)
    assert not np.array_equal(a,other)
    assert not np.array_equal(a[1:],ref[1:])


@pytest.mark.parametrize('method',['tracking','penalty','hard','smooth'])
def test_step_constraints_and_geometry(method):
    c=Config(duration_s=4.,dt_s=.05)
    r=simulate(c,'noisy',method)
    z=r['states']; lo,hi=global_bounds(c)
    assert np.isfinite(z).all()
    assert np.all(z>=lo-1e-8) and np.all(z<=hi+1e-8)
    assert np.max(np.abs(np.diff(z,axis=0))-step_limits(c))<1e-8
    assert min(np.min(common_inequalities(x,c)) for x in z)>-1e-8
    if method in ['hard','smooth']:
        # Check geometry independently in physical coordinates, not the same helper.
        b=z[:,:2]*c.length_m;t=r['tips'];v=t-b
        distance=np.abs(b[:,0]*v[:,1]-b[:,1]*v[:,0])/np.linalg.norm(v,axis=1)
        assert distance.max()<1e-8
    assert r['metrics']['rejected_steps']==0


def test_aggressive_target_keeps_constraints_even_if_solver_reports_failure():
    # Time compression is deliberately outside the nominal trajectory speed.
    # A nonlinear optimizer can report a line-search failure; feasibility and
    # truthful status reporting must hold regardless of that solver outcome.
    c=Config(duration_s=1.,dt_s=.05)
    r=simulate(c,'noisy','hard')
    assert r['metrics']['rcm_max_mm']<1e-4
    assert r['metrics']['step_limit_violation_normalized']<1e-8
    assert r['metrics']['rejected_steps']==sum(not s['accepted'] for s in r['steps'])
    # The reference is a closed curve: progress is measured over the whole run,
    # not by final displacement (which should return near the initial pose).
    assert np.max(np.linalg.norm(r['tips']-r['tips'][0],axis=1))>5e-3


def test_stationary_target_has_known_optimal_pose():
    c=Config();z=initial_state(c);target=tip_normalized(z)*c.length_m
    value,grad=objective_and_gradient(z,z,np.zeros(3),target,c,20,2)
    assert abs(value)<1e-25
    assert np.linalg.norm(grad)<1e-12


def test_solver_failure_is_logged_and_holds_previous_pose(monkeypatch):
    from rcm_sim import experiments
    monkeypatch.setattr(experiments,'minimize',lambda *a,**k:SimpleNamespace(
        x=np.array([99.,99.,99.]),success=False,nit=1,message='deliberate test failure'))
    c=Config(duration_s=.2,dt_s=.05)
    r=simulate(c,'arc','hard')
    np.testing.assert_array_equal(r['states'],np.tile(initial_state(c),(5,1)))
    assert r['metrics']['rejected_steps']==4
    assert len(r['failures'])==4


@pytest.mark.parametrize('kw',[{'dt_s':0},{'length_m':.1},{'noise_std_m':-1},
                              {'duration_s':.31},{'effort_weight':0},
                              {'angular_speed_rad_s':float('nan')}])
def test_invalid_config_rejected(kw):
    with pytest.raises(ValueError):Config(**kw)
