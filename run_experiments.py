"""Run reproducible experiments and generate a completely offline viewer."""
import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys

import numpy as np

from rcm_sim.model import Config, tip_normalized, rcm_residual
from rcm_sim.experiments import METHODS, SCENARIOS, simulate

ROOT = Path(__file__).resolve().parent


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export_run(run, directory, cfg):
    name = f"{run['scenario']}_{run['method']}_seed{run['metrics']['seed']}"
    rows = []
    for i,t in enumerate(run['time']):
        z = run['states'][i]
        status = run['steps'][i-1] if i else {}
        rows.append({'time_s':t, 'base_x_m':z[0]*cfg.length_m,
                     'base_y_m':z[1]*cfg.length_m, 'theta_rad':z[2],
                     'tip_x_m':run['tips'][i,0], 'tip_y_m':run['tips'][i,1],
                     'reference_x_m':run['reference'][i,0],
                     'reference_y_m':run['reference'][i,1],
                     'observed_x_m':run['observed'][i,0],
                     'observed_y_m':run['observed'][i,1],
                     'tracking_error_mm':run['tracking'][i]*1000,
                     'signed_rcm_error_mm':run['rcm'][i]*1000,
                     'solver_success':status.get('success',''),
                     'step_accepted':status.get('accepted',''),
                     'solver_iterations':status.get('iterations',''),
                     'solver_ms':status.get('solve_ms',''),
                     'objective':status.get('objective',''),
                     'solver_message':status.get('message','initial state')})
    write_csv(directory/f'{name}.csv', rows)
    return name


def portable_run(r, cfg):
    # Viewer consumes recorded results; it does not solve or invent trajectories.
    rounding = lambda arr: np.round(arr,9).tolist()
    return {'method':r['method'], 'metrics':r['metrics'],
            'base':rounding(r['states'][:,:2]*cfg.length_m),
            'theta':rounding(r['states'][:,2]), 'tips':rounding(r['tips']),
            'tracking_mm':rounding(r['tracking']*1000),
            'rcm_mm':rounding(np.abs(r['rcm'])*1000),
            'accepted':[True]+[x['accepted'] for x in r['steps']]}


def check_integrity(runs):
    issues=[]
    for r in runs:
        m=r['metrics']
        if not np.isfinite(r['states']).all():
            issues.append(f"{m['scenario']}/{m['method']}: nonfinite states")
        for key in ['common_constraint_violation_normalized','box_violation_normalized',
                    'step_limit_violation_normalized']:
            if m[key]>2e-8:
                issues.append(f"{m['scenario']}/{m['method']}: {key}={m[key]}")
        if METHODS[m['method']]['hard'] and m['rcm_max_mm']>1e-4:
            issues.append(f"{m['scenario']}/{m['method']}: RCM error too large")
    if issues:
        raise RuntimeError('\n'.join(issues))


def build_notes(path, main_runs, repetitions, sweep):
    lines=['# 本次仿真结果', '',
           '所有数值来自本次实际计算。模型是二维、无接触的运动学虚拟平台；未模拟组织变形、力反馈、商业机械臂或临床手术。', '',
           '| 场景 | 方法 | 跟踪RMSE mm | 最大切口偏移 mm | 速度变化指标 | 拒绝步数 |',
           '|---|---|---:|---:|---:|---:|']
    for r in main_runs:
        m=r['metrics']
        lines.append(f"| {SCENARIOS[r['scenario']]} | {METHODS[r['method']]['label']} | "
                     f"{m['tracking_rmse_mm']:.4f} | {m['rcm_max_mm']:.6g} | "
                     f"{m['velocity_change_rms_index']:.5f} | {m['rejected_steps']} |")
    lines += ['', '## 如何解读', '',
              '- 仅跟踪对照用于观察缺少RCM要求时的行为，其可行集合与显式约束方法不同，不能只按跟踪误差给方法排名。',
              '- 惩罚法使用有限权重，通常允许非零切口偏移；显式约束要求几何残差为零至数值容差。',
              '- 平滑项惩罚相邻位姿增量之差；它可能降低抖动，也可能增加跟踪滞后。请以各场景实测结果为准。',
              '- “速度变化指标”为归一化平移与转角速度的相邻差的RMS，是混合尺度指标，不是能耗或组织作用力。',
              '- 超出可达范围场景的目标位置允许有残差。跟踪不准确不等同于求解器失败。',
              '- 计时为本机墙钟时间，受首次加载和系统负载影响，不构成实时控制保证。',
              '- 动画按离散状态播放，离散约束检查不构成连续时间约束证明。', '']
    if repetitions:
        lines += ['## 定位噪声重复实验', '',
                  '采用5个固定随机种子（40到44），所有方法共享每个种子的目标观测。下表为5次指标的均值 ± 样本标准差。', '',
                  '| 方法 | 跟踪RMSE mm | 速度变化指标 |', '|---|---:|---:|']
        for method in METHODS:
            items=[m for m in repetitions if m['method']==method]
            a=np.array([m['tracking_rmse_mm'] for m in items])
            b=np.array([m['velocity_change_rms_index'] for m in items])
            lines.append(f"| {METHODS[method]['label']} | {a.mean():.4f} ± {a.std(ddof=1):.4f} | {b.mean():.5f} ± {b.std(ddof=1):.5f} |")
        hard=[m for m in repetitions if m['method']=='hard']
        smooth=[m for m in repetitions if m['method']=='smooth']
        hm=np.mean([m['tracking_rmse_mm'] for m in hard])
        sm=np.mean([m['tracking_rmse_mm'] for m in smooth])
        hv=np.mean([m['velocity_change_rms_index'] for m in hard])
        sv=np.mean([m['velocity_change_rms_index'] for m in smooth])
        lines += ['', f'本次重复实验：平滑方法的平均跟踪RMSE为 {sm:.4f} mm，显式约束无平滑方法为 {hm:.4f} mm；',
                  f'对应速度变化指标分别为 {sv:.5f} 和 {hv:.5f}。该现象仅代表当前模型、参数和测试范围。', '']
    failures=sum(r['metrics']['rejected_steps'] for r in main_runs)
    lines += ['## 执行检查', '',
              f'主实验共 {len(main_runs)} 组；拒绝执行的求解步数为 {failures}。',
              '求解失败或候选状态违反约束时保持上一有效姿态，详情见各CSV及 metadata.json 的 failure_log。', '',
              '## 输出索引', '',
              '- `report.html`：离线交互播放及结果表。',
              '- `summary.csv`：主实验指标。',
              '- `raw/`：主实验和重复实验逐步原始记录。',
              '- `sweeps/`：参数扫描逐步记录。',
              '- `repetitions.csv`：定位噪声重复实验指标。',
              '- `parameter_sweep.csv`：惩罚权重和平滑权重扫描指标。',
              '- `figures/`：PNG和SVG静态图，可用于论文和PPT。',
              '- `animations/noisy_comparison.gif`：可插入PPT的双方法对照动画。',
              '- `metadata.json`：配置、环境、源代码哈希、失败记录。',
              '- `validation.json`：本次所有实验约束与有限性检查。']
    path.write_text('\n'.join(lines),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=ROOT/'config.json')
    parser.add_argument('--output',type=Path,default=ROOT/'results')
    parser.add_argument('--quick',action='store_true',help='Only 16 main runs; skip repetitions and sweeps.')
    args=parser.parse_args()
    cfg=Config.load(args.config)
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    runs=[]
    for scenario in SCENARIOS:
        for method in METHODS:
            r=simulate(cfg,scenario,method)
            runs.append(r)
            export_run(r,out/'raw',cfg)
            m=r['metrics']
            print(f"{scenario:12s} {method:9s} RMSE={m['tracking_rmse_mm']:.3f} mm "
                  f"RCMmax={m['rcm_max_mm']:.6f} mm reject={m['rejected_steps']}",flush=True)
    repetitions=[]
    sweep=[]
    auxiliary=[]
    if not args.quick:
        for seed in range(40,45):
            for method in METHODS:
                r=next((r for r in runs if r['scenario']=='noisy' and r['method']==method),None) if seed==cfg.seed else None
                if r is None:
                    r=simulate(cfg,'noisy',method,seed=seed)
                    auxiliary.append(r)
                repetitions.append(r['metrics'])
                export_run(r,out/'raw',cfg)
            print(f'Noise repetition seed={seed} completed.',flush=True)
        for family,method,weights in [('penalty','penalty',[0.,1.,5.,20.,100.,500.]),
                                      ('smooth','smooth',[0.,.2,1.,2.,10.])]:
            for w in weights:
                kw={'penalty_override':w} if family=='penalty' else {'smooth_override':w}
                r=simulate(cfg,'noisy',method,**kw)
                auxiliary.append(r)
                row={**r['metrics'],'family':family,'weight':w}
                sweep.append(row)
                export_run(r,out/'sweeps'/f'{family}_{w:g}',cfg)
            print(f'{family} parameter sweep completed.',flush=True)
    check_integrity(runs+auxiliary)
    write_csv(out/'summary.csv',[r['metrics'] for r in runs])
    if repetitions: write_csv(out/'repetitions.csv',repetitions)
    if sweep: write_csv(out/'parameter_sweep.csv',sweep)
    sources=sorted(list((ROOT/'rcm_sim').glob('*.py'))+[ROOT/'run_experiments.py',ROOT/'viewer_template.html',args.config])
    metadata={'created_utc':datetime.now(timezone.utc).isoformat(),
              'config':asdict(cfg),'quick':args.quick,'python':sys.version,
              'platform':platform.platform(),
              'versions':{n:importlib.metadata.version(n) for n in ['numpy','scipy','matplotlib']},
              'source_sha256':{str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
              'failure_log':[{'scenario':r['scenario'],'method':r['method'],
                              'seed':r['metrics']['seed'],'failures':r['failures']}
                             for r in runs+auxiliary if r['failures']],
              'references':['https://www.diag.uniroma1.it/~labrob/pub/papers/ICRA13_RCM.pdf',
                            'https://docs.scipy.org/doc/scipy/reference/optimize.minimize-slsqp.html']}
    (out/'metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    validation={'passed':True,'runs_checked':len(runs+auxiliary),
                'accepted_state_constraints_checked':True,
                'rejected_steps':sum(r['metrics']['rejected_steps'] for r in runs+auxiliary),
                'scope':'Discrete-time geometry, box, rate limits and finite values; not continuous-time or hardware validation.'}
    (out/'validation.json').write_text(json.dumps(validation,indent=2),encoding='utf-8')
    payload={'config':asdict(cfg),'methods':METHODS,'scenario_labels':SCENARIOS,
             'metadata':metadata,'summary':[r['metrics'] for r in runs],
             'repetitions':repetitions,'sweep':sweep,'scenarios':{}}
    for scenario in SCENARIOS:
        selected=[r for r in runs if r['scenario']==scenario]
        first=selected[0]
        payload['scenarios'][scenario]={'time':first['time'].tolist(),
            'reference':first['reference'].tolist(),'observed':first['observed'].tolist(),
            'runs':[portable_run(r,cfg) for r in selected]}
    # Inline a real recorded dataset so double-click works without a local server.
    encoded=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('</','<\\/')
    template=(ROOT/'viewer_template.html').read_text(encoding='utf-8')
    (out/'report.html').write_text(template.replace('/*__RESULT_DATA__*/',f'const DATA={encoded};'),encoding='utf-8')
    from rcm_sim.plotting import make_figures
    make_figures(runs,sweep,cfg,out/'figures')
    from rcm_sim.animation import export_animation
    export_animation(out/'raw',cfg,out/'animations'/'noisy_comparison.gif')
    build_notes(out/'本次结果说明.md',runs,repetitions,sweep)
    print(f'Completed. Open: {out / "report.html"}',flush=True)


if __name__=='__main__':
    main()
