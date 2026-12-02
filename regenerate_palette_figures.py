"""Render recorded experiments using the approved palette; never solve again."""
from pathlib import Path
import csv,json,runpy
import numpy as np
from rcm_sim.model import Config
from rcm_sim.experiments import SCENARIOS,METHODS
from rcm_sim.plotting import make_figures
from rcm_sim.animation import export_animation
ROOT=Path(__file__).resolve().parent
cfg=Config.load(ROOT/'config.json')
runs=[]
for scene in SCENARIOS:
 for method in METHODS:
  p=ROOT/'results'/'raw'/f'{scene}_{method}_seed{cfg.seed}.csv'
  with p.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
  def col(k):return np.array([float(r[k]) for r in rows])
  runs.append({'scenario':scene,'method':method,'reference':np.c_[col('reference_x_m'),col('reference_y_m')],
   'tips':np.c_[col('tip_x_m'),col('tip_y_m')],'time':col('time_s'),'tracking':col('tracking_error_mm')/1000,
   'rcm':col('signed_rcm_error_mm')/1000,'states':np.c_[col('base_x_m')/cfg.length_m,col('base_y_m')/cfg.length_m,col('theta_rad')]})
with (ROOT/'results'/'parameter_sweep.csv').open(encoding='utf-8-sig',newline='') as f:sweep=list(csv.DictReader(f))
for r in sweep:
 for key in ['weight','rcm_max_mm','tracking_rmse_mm','velocity_change_rms_index']:r[key]=float(r[key])
make_figures(runs,sweep,cfg,ROOT/'results'/'figures')
print('Re-rendered recorded simulation figures',flush=True)
for p in [ROOT/'paper'/'.build'/'prepare_figures.py',ROOT/'paper'/'.build'/'illustration_update'/'figures.py']:
 runpy.run_path(str(p),run_name='__main__')
 print('Re-rendered '+p.name,flush=True)
export_animation(ROOT/'results'/'raw',cfg,ROOT/'results'/'animations'/'noisy_comparison.gif')
print('Re-rendered recorded animation',flush=True)
