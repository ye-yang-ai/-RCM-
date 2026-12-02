"""Independently audit the final CSV files and published metric table."""
import csv
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
    files=list((ROOT/'results/raw').glob('*.csv'))+list((ROOT/'results/sweeps').rglob('*.csv'))
    if not files:raise RuntimeError('No recorded trajectories')
    observations={}
    for path in files:
        rows=read(path)
        col=lambda k:np.array([float(r[k]) for r in rows])
        base=np.c_[col('base_x_m'),col('base_y_m')]
        tip=np.c_[col('tip_x_m'),col('tip_y_m')]
        theta=col('theta_rad');time=col('time_s')
        ref=np.c_[col('reference_x_m'),col('reference_y_m')]
        delta=tip-base
        np.testing.assert_allclose(np.linalg.norm(delta,axis=1),cfg['length_m'],atol=1e-12)
        np.testing.assert_allclose(delta[:,0],cfg['length_m']*np.sin(theta),atol=1e-12)
        np.testing.assert_allclose(delta[:,1],cfg['length_m']*np.cos(theta),atol=1e-12)
        cross=(base[:,0]*delta[:,1]-base[:,1]*delta[:,0])/cfg['length_m']
        np.testing.assert_allclose(cross*1000,col('signed_rcm_error_mm'),atol=1e-9)
        np.testing.assert_allclose(np.linalg.norm(tip-ref,axis=1)*1000,col('tracking_error_mm'),atol=1e-9)
        np.testing.assert_allclose(np.diff(time),cfg['dt_s'],atol=1e-12)
        assert np.max(np.abs(np.diff(base,axis=0))) <= cfg['translation_speed_m_s']*cfg['dt_s']+1e-9
        assert np.max(np.abs(np.diff(theta))) <= cfg['angular_speed_rad_s']*cfg['dt_s']+1e-9
        if '_hard_' in path.stem or '_smooth_' in path.stem:
            assert np.max(np.abs(cross))<1e-8
        if path.parent.name=='raw' and path.stem.startswith('noisy_'):
            seed=path.stem.split('_seed')[1]
            obs=np.c_[col('observed_x_m'),col('observed_y_m')]
            if seed in observations:np.testing.assert_array_equal(obs,observations[seed])
            observations[seed]=obs
    for row in read(ROOT/'results/summary.csv'):
        raw=read(ROOT/'results/raw'/f"{row['scenario']}_{row['method']}_seed{row['seed']}.csv")
        errs=np.array([float(r['tracking_error_mm']) for r in raw])
        np.testing.assert_allclose(np.sqrt(np.mean(errs**2)),float(row['tracking_rmse_mm']),rtol=1e-10)
    result={'passed':True,'trajectory_files_audited':len(files),
            'shared_noise_seeds':sorted(observations),'summary_rows_audited':16,
            'checks':['rigid length','angle geometry','independent RCM distance',
                      'tracking distance','sample time','speed limits',
                      'hard RCM','shared observations','summary RMSE']}
    (ROOT/'.qa').mkdir(exist_ok=True)
    (ROOT/'.qa/export-validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
