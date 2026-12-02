"""Export a PPT-friendly animation from saved solver records, not keyframes."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
import numpy as np


def export_animation(raw_dir, cfg, destination):
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    fig,axes=plt.subplots(1,2,figsize=(10,5),layout='constrained')
    artists=[]
    for ax,method,title,color in zip(axes,['tracking','smooth'],
        ['Tracking only','Hard RCM + smoothing'],['#2563EB','#9333EA']):
        source=Path(raw_dir)/f'noisy_{method}_seed{cfg.seed}.csv'
        with source.open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.DictReader(f))
        col=lambda k:np.array([float(r[k]) for r in rows])
        base=np.c_[col('base_x_m'),col('base_y_m')]*1000
        tip=np.c_[col('tip_x_m'),col('tip_y_m')]*1000
        ref=np.c_[col('reference_x_m'),col('reference_y_m')]*1000
        ax.axhspan(0,210,color='#edf5f1')
        ax.axhline(0,color='#adbfbb',lw=1)
        ax.plot(ref[:,0],ref[:,1],'--',color='#697d82',lw=1,label='True reference')
        ax.plot([0],[0],'kx',ms=8,label='Fixed port')
        shaft,=ax.plot([],[],color=color,lw=4,marker='o',markersize=4)
        trail,=ax.plot([],[],color=color,lw=1)
        target,=ax.plot([],[],'o',mfc='none',mec='#17333b',ms=7)
        text=ax.text(.02,.02,'',transform=ax.transAxes,fontsize=9,va='bottom')
        ax.set(xlim=(-125,125),ylim=(210,-190),xlabel='x (mm)',ylabel='y, into body (mm)',title=title)
        ax.set_aspect('equal',adjustable='box')
        ax.legend(loc='upper right',fontsize=8)
        ax.grid(alpha=.15)
        artists.append((shaft,trail,target,text,base,tip,ref,
                        col('tracking_error_mm'),col('signed_rcm_error_mm'),col('time_s')))
    fig.suptitle('Recorded planar kinematic simulation | noisy target observations')
    def update(k):
        for shaft,trail,target,text,base,tip,ref,error,rcm,time in artists:
            shaft.set_data([base[k,0],tip[k,0]],[base[k,1],tip[k,1]])
            trail.set_data(tip[:k+1,0],tip[:k+1,1])
            target.set_data([ref[k,0]],[ref[k,1]])
            text.set_text(f't={time[k]:.2f} s\nTracking error={error[k]:.2f} mm\nRCM deviation={abs(rcm[k]):.3g} mm')
    n=len(artists[0][4]);stride=max(1,round(.08/cfg.dt_s))
    frames=list(range(0,n,stride))
    if frames[-1]!=n-1:frames.append(n-1)
    movie=FuncAnimation(fig,update,frames=frames,interval=cfg.dt_s*stride*1000,repeat=False)
    movie.save(destination,writer=PillowWriter(fps=1/(cfg.dt_s*stride)),dpi=100)
    plt.close(fig)
