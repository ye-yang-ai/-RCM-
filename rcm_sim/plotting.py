"""Publication-sized figures; English labels avoid host-specific CJK fonts."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from .experiments import METHODS, SCENARIOS

COLORS={'tracking':'#2563EB','penalty':'#EA580C','hard':'#16A34A','smooth':'#9333EA'}
NAMES={'tracking':'Tracking only','penalty':'RCM penalty','hard':'Hard RCM','smooth':'Hard RCM + smoothing'}


def make_figures(runs,sweep,cfg,out):
    out.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,
                         'axes.spines.top':False,'axes.spines.right':False,
                         'svg.fonttype':'none'})
    for scenario in SCENARIOS:
        selected=[r for r in runs if r['scenario']==scenario]
        ref=selected[0]['reference']*1000
        fig,axes=plt.subplots(2,2,figsize=(11,8),layout='constrained')
        ax=axes[0,0]
        ax.plot(ref[:,0],ref[:,1],color='#333333',ls='--',label='True reference',lw=2)
        ax.scatter([0],[0],marker='x',s=65,color='#333333',label='Port')
        ax.axhline(0,color='#aaaaaa',lw=.8)
        for r in selected:
            method=r['method']; c=COLORS[method]
            tips=r['tips']*1000
            ax.plot(tips[:,0],tips[:,1],color=c,label=NAMES[method],lw=1.4)
            axes[0,1].plot(r['time'],r['tracking']*1000,color=c,label=NAMES[method])
            axes[1,0].plot(r['time'],np.abs(r['rcm'])*1000,color=c)
            v=np.diff(r['states'],axis=0)/cfg.dt_s
            a=np.linalg.norm(np.diff(v,axis=0),axis=1)
            axes[1,1].plot(r['time'][2:],a,color=c)
        ax.set(xlabel='x (mm)',ylabel='y, into body (mm)',title='Tip trajectories')
        ax.set_aspect('equal',adjustable='datalim'); ax.invert_yaxis()
        ax.legend(fontsize=8,loc='best')
        axes[0,1].set(xlabel='Time (s)',ylabel='Tracking error (mm)',title='Error to true reference')
        axes[1,0].set(xlabel='Time (s)',ylabel='Point-to-axis distance (mm)',title='RCM deviation')
        axes[1,1].set(xlabel='Time (s)',ylabel='Normalized velocity change',title='Step-to-step velocity change')
        for a in axes.flat: a.grid(alpha=.2)
        fig.suptitle(f'Planar kinematic simulation: {scenario} | dt={cfg.dt_s:g} s')
        fig.savefig(out/f'{scenario}.png',dpi=180)
        fig.savefig(out/f'{scenario}.svg')
        plt.close(fig)
    if sweep:
        fig,axes=plt.subplots(1,3,figsize=(13,4),layout='constrained')
        p=[m for m in sweep if m['family']=='penalty']
        s=[m for m in sweep if m['family']=='smooth']
        axes[0].plot([m['weight'] for m in p],[m['rcm_max_mm'] for m in p],'o-',color=COLORS['penalty'])
        axes[0].set(xlabel='Penalty weight',ylabel='Max RCM deviation (mm)',title='Finite penalty vs RCM accuracy',xscale='symlog')
        axes[1].plot([m['weight'] for m in s],[m['tracking_rmse_mm'] for m in s],'o-',color=COLORS['smooth'])
        axes[1].set(xlabel='Smoothing weight',ylabel='Tracking RMSE (mm)',title='Tracking cost of smoothing')
        axes[2].plot([m['weight'] for m in s],[m['velocity_change_rms_index'] for m in s],'o-',color=COLORS['smooth'])
        axes[2].set(xlabel='Smoothing weight',ylabel='Normalized velocity-change RMS',title='Motion regularity')
        for a in axes: a.grid(alpha=.2)
        fig.savefig(out/'parameter_sweep.png',dpi=180)
        fig.savefig(out/'parameter_sweep.svg')
        plt.close(fig)
